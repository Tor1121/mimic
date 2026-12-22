# SPDX-License-Identifier: Apache-2.0
"""Cross-check recorder TSV, pytest totals and scope for a complete software run."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


def collect(mode, directory):
    source = directory / (mode + ".tsv")
    data = (directory / "pytest.log").read_text()
    rows = [row.split("\t") for row in source.read_text().splitlines()]
    if not rows or any(len(r) != 4 or r[3] != "identical" for r in rows):
        raise ValueError("Missing or differing replay")
    ids = Counter(row[0] for row in rows)
    if len(rows) != len(ids):
        raise ValueError(f"Duplicate tests {ids.most_common(2)}")
    totals = re.findall(r"replayed on the Verilog: (\d+) tests, (\d+) chips, (\d+) clocks", data)
    counts = [len(rows), sum(int(row[1]) for row in rows), sum(int(row[2]) for row in rows)]
    if len(totals) != (39 if mode == "heldout" else 1):
        raise ValueError("Missing replay summary")
    if counts != [sum(map(int, col)) for col in zip(*totals)]:
        raise ValueError("Recorder totals do not match the TSV")
    passed, xfailed, excluded = [sum(map(int, re.findall(r"(\d+) " + pattern, data)))
                                for pattern in ("passed", "xfailed", "models that a test made different")]
    if passed + xfailed != counts[0]:
        raise ValueError("Pytest totals do not match the TSV")
    if mode == "heldout" and (passed, xfailed) != (733, 0):
        raise ValueError("Unexpected held-out case count")
    if mode == "common" and (counts[0] != 2852 or counts[2] < 40_000_000):
        raise ValueError("Insufficient common replay coverage")
    if mode == "device" and counts[0] != 123:
        raise ValueError("Unexpected device suite size")
    return dict(mode=mode, tree=(directory / "tree").read_text().strip(), passed=passed,
                xfailed=xfailed, tests=len(rows), models=counts[1], clocks=counts[2],
                excluded_models=excluded, tsv_sha256=sha256(source.read_bytes()).hexdigest())


if __name__ == "__main__":
    print(json.dumps(collect(sys.argv[1], Path(sys.argv[2])), indent=2))
