# SPDX-License-Identifier: Apache-2.0
"""Audit the whole-package runs with responding external devices."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from disconnect import BASE
from receipt import HERE, git, spec


def audit(folder, variant):
    chip = folder/"chip"
    stage = json.loads((HERE.parent/"identity.json").read_bytes())["variants"][variant]
    original = spec(stage["tree"], "src", "test", "sw")
    extra = spec(BASE, "sw/tests/test_no_host.py", "sw/no_host", "test/no_host.py")
    if not extra or set(original) & set(extra):
        raise ValueError("Missing or conflicting peer sources")
    for name, blob in {**original, **extra}.items():
        path = chip/name
        data = path.read_bytes()
        if path.is_symlink() or sha1(f"blob {len(data)}\0".encode()+data).hexdigest() != blob:
            raise ValueError("Changed "+name)
    if not re.search(r"^7 passed in ", (folder/"model.log").read_text(), re.M):
        raise ValueError("Missing model checks")
    tests = ET.parse(chip/"test/results.xml").findall(".//testcase")
    timing = {t.get("name"): float(t.get("sim_time_ns")) for t in tests}
    names = {"ethernet": "address_answer", "i2c": "watch_and_replace"}
    if (len(tests) != 2 or set(timing) != set(names.values()) or
            any(len(t) or t.get("classname") != "no_host" for t in tests)):
        raise ValueError("Missing or failed package test")
    log = (folder/"chip.log").read_text()
    simulator, = re.findall(r"Running on (.+) version ", log)
    if not re.search(r"TESTS=2 PASS=2 FAIL=0 SKIP=0\b", log):
        raise ValueError("Incomplete package summary")
    baseline = json.loads((HERE/"after.json").read_bytes())
    lines = (folder/"audit.log").read_text().splitlines()
    if len(lines) != 2:
        raise ValueError("Missing or repeated audit")
    records = {}
    for name, key in names.items():
        ref = baseline["examples"][name]
        source = f"sw/no_host/traces/{name}.csv.gz"
        raw = decompress((folder/f"measured/{name}.csv.gz").read_bytes())
        if raw != decompress(git("show", BASE+":"+source)):
            raise ValueError("Changed peer response "+name)
        expected = (f"{name}.csv.gz cut {ref['cutoff']} SPI transactions before "
                    f"{ref['transactions']} after 0 store writes ")
        line, = [s for s in lines if expected in s]
        writes, last = line.split(expected)[1].split(" last MOSI ")
        if int(writes) <= 0 or last != {"ethernet": "800b000000", "i2c": "800f000000"}[name]:
            raise ValueError("Missing host setup")
        records[name] = dict(sim_time_ns=timing[key], changed_rows=len(raw.splitlines())-1,
                             csv_sha256=sha256(raw).hexdigest(), store_writes=int(writes),
                             quiet_clocks=ref["quiet_clocks"], spi_after_cutoff=0)
    return dict(variant=variant, tree=stage["tree"], source=stage["src"], peer_source=BASE,
                simulator=simulator, software=7, package=2, examples=records)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=("c2", "e1"))
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.folder, args.variant), sort_keys=True, indent=2))
