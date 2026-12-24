# SPDX-License-Identifier: Apache-2.0
"""Two renderings of one clock measurement on the archived E1 guides."""
import json

import pytest

from routing import budget, mid
from saved_clocks import saved_timing


def reference():
    return json.loads(mid.raw(budget.HERE/"e1-49-after-clustering.json"))["rows"]


def test_both_formats_agree_with_the_original_line():
    rows = reference()
    assert len(rows)==7
    for r in rows:
        result = saved_timing(r["reports"],r["corner"],r["metrics"])
        assert len(result)==4
    r, = [r for r in rows if r["corner"]=="nom_slow_1p08V_125C" and
          r["views"]["odb"].startswith("dc7628ef")]
    key = "clock__skew__worst_setup"
    assert r["metrics"][key]==1.04275
    assert "1.042751 setup skew" in r["reports"]["skew.max.rpt"]
    assert saved_timing(r["reports"],r["corner"],r["metrics"])[key]==1.0427512481960264


@pytest.mark.parametrize("damage",["json","text","source","corner","duplicate","slack","arc"])
def test_reject_a_difference_in_either_rendering(damage):
    r = reference()[-1]
    source = r["reports"]
    key = "clock__skew__worst_setup"
    if damage=="json":
        r["metrics"][key] += 0.000001
    elif damage=="text":
        source["skew.max.rpt"] = source["skew.max.rpt"].replace("0.690931 setup","0.690933 setup")
    elif damage=="source":
        source["skew.max.rpt"] = source["skew.max.rpt"].replace("0.69093","0.69095",1)
    elif damage=="corner":
        source["skew.max.rpt"] = source["skew.max.rpt"].replace(r["corner"],"another",1)
    elif damage=="duplicate":
        source["ws.min.rpt"] += source["ws.min.rpt"]
    elif damage=="slack":
        source["ws.max.rpt"] = source["ws.max.rpt"].replace("5.995129451453221\n","5.995129451453222\n",1)
    elif damage=="arc":
        source["ws.max.rpt"] = source["ws.min.rpt"]
    with pytest.raises(ValueError):
        saved_timing(source,r["corner"],r["metrics"])
