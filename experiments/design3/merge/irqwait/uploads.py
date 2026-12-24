# SPDX-License-Identifier: Apache-2.0
"""Search actual uploaded images independently of source mnemonics."""
from base64 import b64decode
from collections import Counter
from gzip import decompress
from hashlib import sha256
import json
from struct import unpack_from
import re
import zlib

from survey import LAB, require, wait
from mimic import regs as r


def packed(block):
    return zlib.decompress(b64decode(block, validate=True))


def captures():
    for row in json.loads((LAB / "viewer/roundtrip.json").read_bytes()):
        yield "roundtrip-" + row["name"], packed(row["tape"]), row["replay_sha256"]
    for p in sorted((LAB / "learn/evidence").glob("*.json")):
        row = json.loads(p.read_bytes())
        if "tape" in row:
            yield "learn-" + p.stem, packed(row["tape"]), row["sha256"]
    row = json.loads((LAB / "live/warning.json").read_bytes())
    yield "warning", packed(row["setup"]), row["sha256"]
    for p in sorted((LAB / "loop").glob("*.gz")):
        yield "loop-" + p.stem[:8], decompress(p.read_bytes()), p.stem
    for p in sorted((LAB / "boot/evidence").glob("*/receipt.json")):
        rows = json.loads(p.read_bytes())
        for unit in ("host", "device"):
            raw = decompress(p.with_name(unit + ".bin.gz").read_bytes())
            yield f"boot-{p.parent.name}-{unit}", raw, rows[unit]["replay_sha256"]


def scan():
    # Count uploads, not unique opcodes or runtime issues. A payload or
    # a store word may coincide with an instruction by chance.
    classes = {r.IMEM_DATA: "imem", r.STORE_DATA: "store"}
    for sm in range(4):
        classes[r.sm_reg(sm, r.SM_INSTR)] = "force"
        classes[r.sm_reg(sm, r.SM_TXF)] = "tx"
    summary = {}
    for name, raw, digest in captures():
        require(len(raw) % 16 == 0 and sha256(raw).hexdigest() == digest, name)
        counts = Counter()
        words = Counter()
        locations = []
        config = {}
        launch = None
        cursor = 0
        flags = raw[4::16]
        for m in re.finditer(b"[\x02-\x07\x0c-\x0f]", flags):
            tick = m.start()
            address, value = unpack_from("<BI", raw, tick * 16 + 5)
            location = cursor
            if address == r.STORE_DATA:
                cursor = (cursor + 1) & 1023
            if not flags[tick] & 2:
                continue
            if address == r.STORE_PTR:
                cursor = value & 1023
            if address == r.CTRL and (value & 15) == 15:
                launch = dict(config)
            config[address] = value
            kind = classes.get(address)
            if kind is None:
                continue
            counts[kind] += 1
            if wait(value):
                words[f"{kind}:{value & 65535:04x}"] += 1
                if kind == "store":
                    locations.append((location, value & 65535))
        require(counts["imem"] > 0, name + " missing instruction upload")
        entry = dict(clocks=len(flags), sha256=digest, writes=dict(counts), hits=dict(words))
        if name.startswith("boot-") and name.endswith("-host"):
            require(launch is not None, name + " missing simultaneous launch")
            require(locations[:1] == [(14 * 32 + 29, 0xc026)] and len(locations) == 16,
                    name + " wrong page content")
            require(all(addr >= 15 * 32 and addr % 2 == 0 and w == 0xc024
                        for addr, w in locations[1:]), name + " wrong stream layout")
            entry["store_locations"] = [addr for addr, w in locations]
            for sm, width, base in [(1, 3, 24), (2, 4, 27)]:
                ex = launch[r.sm_reg(sm, r.SM_EXECCTRL)]
                pc = launch[r.sm_reg(sm, r.SM_PINCTRL)]
                require((ex >> 30) & 1 and pc >> 29 == width and (pc >> 10) & 31 == base,
                        f"{name} SM{sm} side-set")
                require(all(not w & 0x1000 for addr, w in locations), name + " side active")
        summary[name] = entry
    return summary


if __name__ == "__main__":
    print(json.dumps(scan(), indent=2))
