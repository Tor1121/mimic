# SPDX-License-Identifier: Apache-2.0
"""Prove the coincident-clock limit reproduces every original package sample."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONTROL = HERE.parent/"pins/evidence/lost"


def compare(host, device, accesses, arm, original=CONTROL):
    base = decompress((original/"pins.gz").read_bytes())
    expected = decompress((original/"inputs.gz").read_bytes())
    assert len(host) == len(device) and 3*len(host) == 2*len(base)
    for side, raw, fields in (("host", host, [0, 3, 4, 5]), ("device", device, [1, 6, 7, 8])):
        for index, previous in enumerate(fields):
            assert raw[index::6] == base[previous::9], (side, index)
    assert host[4::6] == host[5::6] == base[2::9]
    assert device[4:6*arm:6] == device[5:6*arm:6] == base[2:9*arm:9]
    assert device[6*arm+4::6] == expected[::2] and device[6*arm+5::6] == expected[1::2]
    assert accesses == decompress((original/"access.json.gz").read_bytes())
    return dict(base=sha256(base).hexdigest(), receiver=sha256(expected).hexdigest(),
                controller=sha256(accesses).hexdigest(), clocks=len(host)//6)


def check(folder):
    assert __debug__
    run = json.loads((folder/"run.json").read_bytes())
    assert run["phase"] == run["offset"] == 0
    raw = [decompress((folder/f"{name}.gz").read_bytes()) for name in ("host", "device", "access.json")]
    assert sha256(raw[0]).hexdigest()==run["host"] and sha256(raw[1]).hexdigest()==run["device"]
    return compare(*raw, run["armed"])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    print(json.dumps(check(p.parse_args().folder), indent=2))
