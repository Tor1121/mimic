# SPDX-License-Identifier: Apache-2.0
"""Exercise the receipt reader independently of either simulator."""

import pytest

from receipt import EXPECTED, collect


def inputs(path):
    ids = sorted(EXPECTED)
    groups = []
    for i in range(37):
        count = 690 if not i else 1
        groups.append([f"runs/{i}/test.py::run[{j}]" for j in range(count)])
    groups += [["verif/heldout/runs3/caliper/test_caliper.py::test_plain"] + ids[:3], ids[3:]]
    report, rows = [], []
    for i, group in enumerate(groups):
        marks = "".join("x" if node in EXPECTED else "." for node in group)
        chips, clocks = (878, 128_455_331) if not i else (1, 1)
        rows.extend(f"{node}\t{chips if j == 0 else 0}\t{clocks if j == 0 else 0}\tidentical"
                    for j, node in enumerate(group))
        report.append(f"{marks}  [100%]\nreplayed on the Verilog: {len(group)} tests, {chips} chips, "
                      f"{clocks} clocks\n{marks.count('.')} passed, {marks.count('x')} xfailed in 0.02s")
    (path / "tree").write_text("ab" * 20)
    (path / "heldout.tsv").write_text("\n".join(rows) + "\n")
    (path / "pytest.log").write_text("\n".join(report) + "\n")


def test_positive(tmp_path):
    inputs(tmp_path)
    check = collect("heldout", tmp_path)
    assert check["xfail_ids"] == sorted(EXPECTED)
    assert check["passed"] == 727 and check["xfailed"] == 6


@pytest.mark.parametrize("filename,old,new", [
    ("pytest.log", ".xxx", "xxx."), ("pytest.log", ".xxx", "...."),
    ("pytest.log", "4 tests", "3 tests"), ("pytest.log", "3 xfailed", "0 xfailed"),
    ("heldout.tsv", "reading1", "reading4"), ("heldout.tsv", "identical", "different"),
    ("heldout.tsv", "128455331", "128455330"), ("heldout.tsv", "run[1]", "run[0]"),
    ("heldout.tsv", "runs/2/", "runs/1/"),
])
def test_damage(tmp_path, filename, old, new):
    inputs(tmp_path)
    file = tmp_path / filename
    text = file.read_text()
    assert old in text
    file.write_text(text.replace(old, new, 1))
    with pytest.raises(ValueError):
        collect("heldout", tmp_path)
