# SPDX-License-Identifier: Apache-2.0
"""Cross-check recorder TSV, pytest totals and scope for a complete software run."""
from collections import Counter
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import re
import sys


EXPECTED = {
    f"verif/heldout/runs3/{suite}/test_{suite}.py::test_{test}[{param}{i}]"
    for i in range(3)
    for suite, test, param in (("caliper", "caliper_measurements", "reading"),
                               ("cjtag", "seven_toggle_sigrok", "case"))
}


def heldout(rows, data):
    """One pytest process per file. Match its progress marks to recorder node IDs."""
    groups = [(name, list(group)) for name, group in
              groupby(rows, lambda r: r[0].split("::", 1)[0])]
    parts = data.split("replayed on the Verilog: ")
    if len(set(name for name, _ in groups)) != 39 or len(groups) != len(parts) - 1:
        raise ValueError("Missing, repeated or out-of-order file")
    expected = set()
    for i, (name, cases) in enumerate(groups):
        # Tests with unbuffered output can split a row of dots over several lines.
        marks = "".join(re.findall(r"^([.x]+)(?: +\[ *\d+%\])? *$", parts[i], re.M))
        summary = re.match(r"(\d+) tests, (\d+) chips, (\d+) clocks", parts[i + 1])
        counts = [len(cases), sum(int(r[1]) for r in cases), sum(int(r[2]) for r in cases)]
        if len(marks) != len(cases) or not summary or list(map(int, summary.groups())) != counts:
            raise ValueError(f"Recorder or progress marks disagree for {name}")
        expected.update(r[0] for mark, r in zip(marks, cases) if mark == "x")
    if expected != EXPECTED:
        raise ValueError(f"Changed expected failures {sorted(expected ^ EXPECTED)}")
    return sorted(expected)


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
    detail = {}
    if mode == "heldout":
        if (passed, xfailed) != (727, 6) or counts != [733, 916, 128_455_369]:
            raise ValueError("Unexpected held-out totals")
        detail["xfail_ids"] = heldout(rows, data)
    if mode == "common" and ((passed, xfailed) != (2820, 32) or counts[2] < 40_000_000):
        raise ValueError("Insufficient common replay coverage")
    if mode == "device" and (passed, xfailed) != (123, 0):
        raise ValueError("Unexpected device suite size")
    return dict(mode=mode, tree=(directory / "tree").read_text().strip(), passed=passed,
                xfailed=xfailed, tests=len(rows), models=counts[1], clocks=counts[2],
                excluded_models=excluded, tsv_sha256=sha256(source.read_bytes()).hexdigest(),
                **detail)


if __name__ == "__main__":
    print(json.dumps(collect(sys.argv[1], Path(sys.argv[2])), indent=2))
