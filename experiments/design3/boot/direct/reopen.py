# SPDX-License-Identifier: Apache-2.0
"""Check the saved wires without an HDL toolchain or the Python chip model."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit import check_case, review
from commands import HERE, LATE, START, prepare, require
from edges import lines, resolve, samples
from run import CASES


def damage(start, evidence):
    """Change one observation at a time. These are copies in memory."""
    n = 0
    raw = samples(evidence, "valid")
    original = lines(raw)
    idle = lines(samples(evidence, "empty"))
    _, delay, value = CASES["valid"]
    request = "valid", delay+30, value

    def reject(fn, *args):
        nonlocal n
        try:
            fn(*args)
        except (AssertionError, ValueError):
            n += 1
        else:
            raise ValueError("Damage went undetected")

    require(resolve(raw, original, idle, request) == "DATA0", "Invalid positive control")
    for who in (0, 1):
        for pos in (0, 1, 2, 4, 7, 10, 11, 12):
            copy = list(raw)
            fault = bytearray(raw[who])
            fault[16*41930+pos] ^= 1
            copy[who] = bytes(fault)
            reject(resolve, copy, original, idle, request)
    reject(resolve, raw, original, idle, ("valid", delay+31, value))
    reject(resolve, raw, original, idle, ("valid", delay+30, "0011223344556677"))
    reject(resolve, [raw[0][16:], raw[1]], original, idle, request)
    # A wrong CRC, an absent reply or an attempted access after publication
    # cannot be reported as a successful transfer.
    for label in ("bad", "empty", "missed"):
        reject(check_case, start, samples(evidence, label), "ok", delay, value, "valid")
    return n


def read_archive(controls):
    evidence = HERE/"evidence"
    build = json.loads((evidence/"build.json").read_bytes())
    meta = json.loads((evidence/"run.json").read_bytes())
    require(build["wire.cpp"] == sha256((HERE/"wire.cpp").read_bytes()).hexdigest()
            and meta["binary"] == build["wire"], "Different simulator")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        prepare(folder)
        prefix = []
        for who, clocks in (("host", 3097), ("device", 652)):
            # Both direct RTL prefixes were identical to this archived pair.
            # Store them only once. review() checks both recomposed digests.
            data = decompress((LATE/f"{who}.bin.gz").read_bytes())[:16*(START+clocks)]
            prefix.append(data)
            (folder/f"start.{who}").write_bytes(data)
        for name in ("run.json", *(f.name for f in evidence.glob("*.gz"))):
            (folder/name).write_bytes((evidence/name).read_bytes())
        report = review(folder)
        require(json.loads((HERE/"receipt.json").read_bytes()) == report, "Changed receipt")
        print(f"Verified {len(report['trials'])} connected trials")
        typed = HERE/"fresh"
        for name in ("run.json", "fresh.host.gz", "fresh.device.gz"):
            (folder/name).write_bytes((typed/name).read_bytes())
        require(json.loads((typed/"run.json").read_bytes())["binary"] == build["wire"],
                "Different manual run")
        fresh = review(folder)
        require(fresh == json.loads((typed/"receipt.json").read_bytes()), "Changed fresh receipt")
        frame = bytes.fromhex(fresh["trials"]["fresh"]["frame"])
        require(frame[52:56]+frame[60:64] == b"mimic-48", "Wrong UDP contents")
        print("Verified the typed report")
        if controls:
            count = damage(prefix, evidence)
            require(count == 22, "Wrong control count")
            print(f"Rejected {count} changed records")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--controls", action="store_true")
    read_archive(p.parse_args().controls)
