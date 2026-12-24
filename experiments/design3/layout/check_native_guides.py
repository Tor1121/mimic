# SPDX-License-Identifier: Apache-2.0
"""Keep the two grouped cases tied to their own positions, guides and router reports."""
from base64 import b64decode
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil

import pytest

from routing import metal3

ROOT = Path(__file__).parent/"routing"
STEM = "e1-49-groups8-m1"


def test_compare_when_the_layer_is_enabled():
    fixed, = [r for r in metal3.fixed_routes() if r["id"]=="groups-floor"]
    fresh = metal3.combined_routes()[0]
    assert fresh["pair"]==fixed["id"] and fresh["id"]=="groups8-m1"
    assert fresh["database"]!=fixed["database"]
    assert (fresh["seconds"],fresh["m1"],fresh["m3"],fresh["total"])==(1233,241,999,1300)
    assert (fresh["clock_nets"],fresh["affected"])==(556,95)
    a,b = [b64decode(r["excess"]) for r in (fixed,fresh)]
    assert len(a)==len(b)==239*98
    assert sum(x>0 and y>0 for x,y in zip(a,b))==85
    assert Counter(b)=={0:22481,1:883,2:58}
    d = json.loads(gzip.decompress((ROOT/f"{STEM}-layers.json.gz").read_bytes()))
    assert len(d["clocks"])==556
    assert d["guides"]["SIGNAL"]["Metal1_nets"]==9517
    terms = Counter()
    for row in d["clocks"].values():
        if row["first"]:
            assert any(k.endswith(("dfrbpq_1/CLK","/A_CLK")) for k in row["inputs"])
            terms.update(row["inputs"])
    assert terms["sg13cmos5l_dfrbpq_1/CLK"]==752
    assert terms["RM_IHPSG13_1P_1024x16_c2_bm_bist/A_CLK"]==1
    assert sum(r["first"] for r in d["clocks"].values())==d["guides"]["CLOCK"]["Metal1_x"]==228
    assert d["guides"]["CLOCK"]["Metal1_y"]==0


def test_native_grid_and_wire():
    raw = gzip.decompress((ROOT/f"{STEM}-grid.log.gz").read_bytes())
    assert sha256(raw).hexdigest()=="40d5d26378b83bde6d8cf5e198283dd98d66d82db95b7391cf11273fc3fb207d"
    for net in ("VPWR","VGND"):
        assert raw.count(f"[INFO PSM-0040] All shapes on net {net} are connected.".encode())==1
        assert raw.count(f"Mimic.CheckPowerGrid finished {net}".encode())==1
    route = metal3.load(ROOT/f"{STEM}-route.json")
    stage = metal3.load(ROOT/f"{STEM}.json")
    assert route["grid"]=={"grid":0,"VPWR":0,"VGND":0}
    assert route["version"]=="3.1.0.dev4" and route["requested"]==49
    assert route["configuration"]=="eff7cc083cc7c26c6d8de897682c67b360cb0750f182542ce8f406aa11feb229"
    assert route["input_sha256"]==stage["outputs"]["resizertimingpostcts"]
    assert route["through_global_seconds"]==6710
    g = route["global_route"]
    assert g["rounds"]==[50] and g["relaxed"]==[]
    assert (g["nets"],g["wire_um"],g["step_seconds"],g["cpu_seconds"])==(43528,4563972,1240.308,483.048)
    assert [g["layers"][m]["overflow"] for m in ("Metal1","Metal2","Metal3","Metal4")]==[241,16,999,44]


@pytest.mark.parametrize("change",["output","input","placement","wire","grid","clock","seed","step"])
def test_do_not_mix_receipts(tmp_path,change):
    for pattern in ("e1-49-groups8-m1*.json*","e1-49-groups8-m1-route.log.gz",
                    "e1-49-seeds.json","e1-49-groups-floor-metal3.json.gz"):
        for path in ROOT.glob(pattern):
            shutil.copyfile(path,tmp_path/path.name)
    path = tmp_path/f"{STEM}-route.json"
    data = metal3.load(path)
    if change in ("output","input"):
        data[change+"_sha256"]["odb"]="f"*64
    elif change=="placement":
        data["placement_outputs"]["nl"]="e"*64
    elif change=="wire":
        data["global_route"]["wire_um"]+=1
    elif change=="grid":
        data["grid"]["VGND"]=1
    elif change=="clock":
        data["global_route"]["config"]["CTS_APPLY_NDR"]="half"
    elif change=="seed":
        data["seed_positions"]="0"*64
    else:
        data["step_count"]-=1
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        metal3.combined_routes(tmp_path)
