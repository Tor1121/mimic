# SPDX-License-Identifier: Apache-2.0
"""Separate completed DRT counts from progress and from later invocations."""
import gzip
from pathlib import Path
import pytest

from routing import iterations

BASE=Path(__file__).parent/"routing"
LOG=gzip.decompress((BASE/"e1-49-ndr-none-probe2.log.gz").read_bytes()).decode()


def test_first_three():
    assert LOG.startswith(gzip.decompress((BASE/"e1-49-ndr-none-probe0.log.gz").read_bytes()).decode())
    rows,=iterations.read(LOG)
    assert [x.get("count") for x in rows]==[68369,39214,36658,None]
    assert rows[0]["categories"]["Recheck"]==14584
    assert rows[1]["layers"]=={"Metal2":29730,"Metal3":8690,"Metal4":794}
    assert rows[2]["layers"]=={"Metal2":27625,"Via2":1,"Metal3":8203,"Via3":1,"Metal4":828}
    assert iterations.totals(rows)==dict(completed=3,cpu=23158,elapsed=8033,last=36658,open_iteration=3)


@pytest.mark.parametrize("old,new",[
    ("Number of violations = 68369.","Number of violations = 53785."),("8182","111111"),("Metal2 Metal3 Metal4","Metal4 Metal3 Metal2"),
    ("Start 1st","Start 3rd"),("Start 0th","Start 1st"),
    ("Recheck","Off Grid"),("Cut Spacing","123"),
    ("[INFO DRT-0199]   Number of violations = 68369.",""),
])
def test_changed_table(old,new):
    assert old in LOG
    with pytest.raises(ValueError):
        iterations.read(LOG.replace(old,new,1))


def test_separate_zero_and_truncated_calls():
    head="[INFO DRT-0195] Start 0th optimization iteration.\n"
    tail=("[INFO DRT-0199]   Number of violations = 0.\n"
          "[INFO DRT-0267] cpu time = 00:00:12, elapsed time = 00:00:04, memory = 49.0 (MB).\n")
    one,two=iterations.read(head+tail+head+tail.split("elapsed")[0])
    assert iterations.totals(one)==dict(completed=1,cpu=12,elapsed=4,last=0,open_iteration=None)
    assert iterations.totals(two)==dict(completed=0,cpu=0,elapsed=0,last=None,open_iteration=0)
