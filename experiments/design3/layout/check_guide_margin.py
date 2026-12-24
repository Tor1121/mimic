# SPDX-License-Identifier: Apache-2.0
"""Replay the measurement reader on the original clock-cluster experiment."""
import copy
import gzip
import json
from pathlib import Path

import pytest

from guide_margin import records, sample
from routing import budget

HERE = Path(__file__).resolve().parent/"routing"


def control():
    return gzip.decompress((HERE/(budget.TAG+"budget-3.2.log.gz")).read_bytes()).decode()


def test_archived():
    before = sample(control(),"before")
    after = sample(control(),"after")
    assert (before["max"],before["min"],before["under_0.30"]) == (1.266200,0.134084,459)
    assert (after["max"],after["min"],after["under_0.30"]) == (3.251131,0.250013,304)
    assert after["cells"]-before["cells"] == 67
    assert after["delays"]-before["delays"] == 49
    assert before["fanout_cap_slew"] == after["fanout_cap_slew"] == [1,0,0]


@pytest.mark.parametrize("key",["run","head","name","folder"])
def test_archives(key):
    rows = json.loads((HERE/(budget.TAG+"guides.json")).read_bytes())
    corrupted = copy.deepcopy(records(rows))
    if key=="run":
        corrupted[0][key]+=1
    elif key=="head":
        corrupted[0][key]="a"*40
    else:
        corrupted[0][key]="foreign"
    with pytest.raises(ValueError):
        records(corrupted)


@pytest.mark.parametrize("key",["Window end before","Limit max ","Limit min ","Slacks 1.266200"])
def test_refuse_partial_window(key):
    original = control()
    assert key in original
    with pytest.raises(ValueError):
        sample(original.replace(key,"missing",1),"before")
