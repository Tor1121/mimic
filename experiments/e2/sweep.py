# SPDX-License-Identifier: Apache-2.0
"""Cross-check three sweeps and two independent fault injections."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


def read(work, name, count):
    raw = (work / (name + ".tsv")).read_bytes()
    rows = [line.split("\t") for line in raw.decode().splitlines()]
    if len(rows) != count or len(set(r[0] for r in rows)) != count:
        raise ValueError(name + " missing or duplicate cases")
    if any(r[1] != "1" or int(r[2]) < 1 or r[3] != "identical" for r in rows):
        raise ValueError(name + " replay failure")
    log = (work / (name + ".log")).read_text()
    clocks = sum(int(r[2]) for r in rows)
    if f"replayed on the Verilog: {count} tests, {count} chips, {clocks} clocks" not in log:
        raise ValueError("Incomplete recorder log")
    data = [tuple(map(int, row)) for row in re.findall(r"^\.*(\d+) (\d+) ([01]) ([01])$", log, re.M)]
    return data, dict(tests=count, clocks=clocks, tsv_sha256=sha256(raw).hexdigest())


def verify(work):
    results = {}
    rows = {}
    for name, count in [("e1.live", 487), ("base.live", 487), ("single", 482), ("control", 1447)]:
        rows[name], results[name] = read(work, name, count)
    offsets = range(25, 507)
    def sweep(eth, ack):
        return [(k, k + 2352, eth, ack) for k in offsets]
    single = [(k, k+2352, int(k >= 114), int(k < 114)) for k in offsets]
    if single != rows["single"] or single != rows["e1.live"][:482]:
        raise ValueError("Unexpected one-unit result")
    if rows["base.live"][:482] != sweep(1, 1):
        raise ValueError("Missed valid transfer")
    for name in ("base.live", "e1.live"):
        if len(rows[name]) != 487:
            raise ValueError("Missing controls")
    if rows["control"] != sweep(1, 1) + sweep(0, 1) + sweep(1, 0):
        raise ValueError("Wrong fault response")
    return results


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2))
