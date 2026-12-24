# SPDX-License-Identifier: Apache-2.0
"""Grid controls and ordered marker matching, including repeated sources."""
from collections import Counter
import gzip
import json
from pathlib import Path

import pytest

from marker_bands import bands, grid, trace

ROOT = Path(__file__).resolve().parent/"routing"


@pytest.mark.parametrize("stem,expected",[
    ("groups8", (5498,7744,10180,13,9165)),
    ("groups8-m1-resized", (1074,3564,18784,3,1158)),
    ("ndr-none-resized", (10768,3173,9481,15,32149))])
def test_control_grids(stem,expected):
    path = ROOT/("e1-49-"+stem+"-metal3.json.gz")
    with gzip.open(path,"rt") as f:
        diff = grid(json.load(f))
    counts = Counter(bands(diff).values())
    assert (counts["over"],counts["adjacent"],counts["other"],max(diff.values()),sum(diff.values()))==expected


def marker(x,y,metal="Metal2",wire="a"):
    return (metal,"Short",(7200*x,7200*y,7200*x+100,7200*y+100),(wire,))


def test_boundary_and_identity():
    diff = {(x,y):0 for x in range(239) for y in range(98)}
    diff[0,0]=3
    tags = bands(diff)
    assert Counter(tags.values())=={"over":1,"adjacent":3,"other":23418}
    same = marker(0,0)
    other = marker(0,0,wire="b")
    near = marker(1,1,"Metal3")
    far = marker(238,97,"Metal4")
    values = trace(tags,Counter([same,same,near,far]),Counter([same,other,near]))
    assert values["bands"]=={"over":2,"adjacent":1,"other":1}
    assert values["identical"].total()==2
    assert values["by_layer"]["Metal3"]=={"adjacent":1}
    assert values["x_bins"]=={0:3,23:1} and values["y_bins"]=={0:3,9:1}
    assert trace(tags,Counter(),None)["identical"] is None
