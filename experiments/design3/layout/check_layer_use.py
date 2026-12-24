# SPDX-License-Identifier: Apache-2.0
"""Cross-check guide spans and the endpoints of clocks using the signal floor."""
from collections import Counter
import gzip
import json
from pathlib import Path

import pytest

from routing import layer_use

ROOT = Path(__file__).parent/"routing"


def test_cell_intervals():
    x = {0:0, 7200:1, 14400:2, 21600:3}
    y = {684000:0, 691200:1, 710640:2}
    assert layer_use.span((0,691200,7200,710640), x, y) == (0,0)
    assert layer_use.span((0,691200,21600,710640), x, y) == (2,0)
    assert layer_use.span((7200,684000,14400,710640), x, y) == (0,1)
    for bad in [(0,684000,14400,710640), (0,691200,0,710640)]:
        with pytest.raises(ValueError):
            layer_use.span(bad, x, y)


@pytest.mark.parametrize("case,nets,affected,intervals,ff,sram", [
    ("original",598,0,0,0,0), ("ndr-none",598,0,0,0,0),
    ("groups8",579,0,0,0,0), ("signal-floor",598,61,213,562,1),
    ("signal-m1",558,81,255,682,1),
])
def test_first_guide_clocks(case,nets,affected,intervals,ff,sram):
    key = "e1-49-"+case
    if case in ("groups8","signal-m1"):
        key += "-route"
    receipt = json.loads((ROOT/(key+".json")).read_bytes())
    if "trials" in receipt:
        receipt = receipt["trials"][case]
    raw = (ROOT/f"e1-49-{case}-layers.json.gz").read_bytes()
    d = json.loads(gzip.decompress(raw))
    assert receipt["output_sha256"]["odb"] == d["odb"]
    route = receipt.get("global_route",receipt)
    assert sum(row["nets"] for row in d["guides"].values()) == route["nets"]
    assert d["layers"]["CLOCK"] == [2,4]
    assert d["layers"]["SIGNAL"] == [1 if affected else 2,4]
    clocks = d["guides"]["CLOCK"]
    assert clocks["nets"] == len(d["clocks"]) == nets
    used = [v for v in d["clocks"].values() if v["first"]]
    assert len(used) == clocks.get("Metal1_nets",0) == affected
    assert sum(c["first"] for c in used) == clocks.get("Metal1_x",0) == intervals
    assert clocks.get("Metal1_y",0) == 0
    assert sum(clocks["Metal%d_boxes"%i] for i in range(1,5)) >= clocks["nets"]
    pins = Counter()
    for row in used:
        inputs = row["inputs"]
        assert any(k.endswith(("dfrbpq_1/CLK","/A_CLK")) for k in inputs)
        pins.update(inputs)
    assert pins["sg13cmos5l_dfrbpq_1/CLK"] == ff
    assert pins["RM_IHPSG13_1P_1024x16_c2_bm_bist/A_CLK"] == sram
