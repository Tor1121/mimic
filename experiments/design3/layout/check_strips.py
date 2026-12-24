# SPDX-License-Identifier: Apache-2.0
"""Recompute areas and moments from the 186 legal rows. Check the raw memberships."""
import gzip
from hashlib import sha256
from itertools import accumulate
from pathlib import Path
import json

import pytest

from routing import strips


def floorplan():
    return "\n"+"\n".join(
        f"ROW r{i} CoreSite {250560 if i<92 else 2880} {3780*(i+1)} {'FS' if i%2 else 'N'} "
        f"DO {3064 if i<92 else 3580} BY 1 STEP 480 0 ;" for i in reversed(range(186)))


def test_row_integration():
    counts, heights = strips.columns(floorplan())
    assert counts == [94]*516+[186]*3064
    assert heights == [94*529200]*516+[186*355320]*3064
    assert sum(counts) == 618408


@pytest.mark.parametrize("old,new", [("r2 ", "r2x CoreSite 0 "), (" 3064 ", " 3063 "),
                                     (" 3780 N ", " 3780 FS "), (" 2880 ", " 3360 ")])
def test_bad_rows(old,new):
    with pytest.raises(ValueError):
        strips.columns(floorplan().replace(old,new,1))


def test_site_proportions():
    root = Path(__file__).parent/"routing"
    doc = json.loads((root/"e1-49-strips.json").read_bytes())
    ref = json.loads((root/"e1-49-bands.json").read_bytes())
    raw = gzip.decompress((root/"e1-49-bands.part.gz").read_bytes())
    assert len(raw.splitlines()) == doc["cells"] == 31552
    assert doc["input"] == ref["input"]
    assert doc["answer"] == ref["answer"] == sha256(raw).hexdigest()
    assert doc["seed"] != ref["seed"]
    assert doc["sites"] == ref["balance"]["before"]
    assert doc["order"] == ref["balance"]["order"]
    assert doc["cuts"] == ref["balance"]["cuts"]
    assert max(doc["cuts"]) == 948 and sum(doc["cuts"]) == 5197
    used = [doc["sites"][i] for i in doc["order"]]
    counts, heights = strips.columns(floorplan())
    assert strips.allocate(used, counts, heights) == doc["strips"]
    # Directly enumerate every site in each strip, independent of the prefix sums.
    start = 0
    for strip, target in zip(doc["strips"], accumulate(used), strict=True):
        stop = strip["stop"]
        assert start == strip["first"] < stop
        sites = [(2880+480*c+240,3780*(r+1)+1890)
                 for r in range(186) for c in range(max(516 if r<92 else 0,start),stop)]
        assert len(sites) == strip["available"]
        assert abs(len(sites)*sum(used)-strip["used"]*618408) <= 186*sum(used)
        for coordinate, key in enumerate(("x","y")):
            assert 2*abs(sum(p[coordinate] for p in sites)-strip[key]*len(sites)) <= len(sites)
        assert 2*abs(sum(counts[:stop])*sum(used)-target*618408) <= 186*sum(used)
        start = stop
    assert start == 3580


@pytest.mark.parametrize("weights", [[0,1], [1,-1], [1,1,1], [2,10000], []])
def test_collapsed_strip(weights):
    with pytest.raises(ValueError):
        strips.allocate(weights,[3,4],[5,5])
