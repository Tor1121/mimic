# SPDX-License-Identifier: Apache-2.0
"""Bind each Metal1 reroute to its own unmodified global-routing inputs."""
from collections import Counter
import gzip
import json
import shutil

import pytest

from routing import metal3


def test_both_controls():
    items = {r["id"]:r for r in metal3.fixed_routes()}
    for key,base,counts,pins in [
        ("signal-floor","ndr-none",(1943,8202,10499,13,4519,61,598),562),
        ("groups-floor","groups8",(163,878,1064,3,788,81,579),740),
    ]:
        row = items[key]
        assert row["base"]==base
        assert tuple(row[k] for k in ("m1","m3","total","peak","positive","affected","clock_nets"))==counts
        path = metal3.HERE/f"e1-49-{key}-layers.json.gz"
        guide = json.loads(gzip.decompress(path.read_bytes()))
        signal = guide["guides"]["SIGNAL"]
        clock = guide["guides"]["CLOCK"]
        report = metal3.load(metal3.HERE/f"e1-49-{key}.json")["global_route"]
        assert report["nets"]==signal["nets"]+clock["nets"]
        used = [r for r in guide["clocks"].values() if r["first"]]
        assert clock["Metal1_x"]==sum(r["first"] for r in used)
        assert not clock.get("Metal1_y")
        endpoints=Counter()
        for r in used:
            endpoints.update(r["inputs"])
            assert any(k.endswith(("dfrbpq_1/CLK","/A_CLK")) for k in r["inputs"])
        assert endpoints["sg13cmos5l_dfrbpq_1/CLK"]==pins
        assert endpoints["RM_IHPSG13_1P_1024x16_c2_bm_bist/A_CLK"]==1


@pytest.mark.parametrize("change", ["odb","sdc","nl","layers","clock","sum","database","log","nets"])
def test_do_not_mix_different_inputs(tmp_path,change):
    for key in ("groups8-route.json","groups8-metal3.json.gz","groups-floor.json",
                "groups-floor-layers.json.gz","groups-floor-metal3.json.gz","groups-floor.log.gz"):
        file="e1-49-"+key
        shutil.copyfile(metal3.HERE/file,tmp_path/file)
    assert len(metal3.fixed_routes(tmp_path))==1
    out=tmp_path/"e1-49-groups-floor.json"
    d=metal3.load(out)
    if change in ("odb","sdc","nl"):
        d["input_sha256"][change]="9"*64
    elif change=="layers":
        d["overrides"]["RT_MIN_LAYER"]="Metal2"
    elif change=="clock":
        d["global_route"]["config"]["RT_CLOCK_MIN_LAYER"]="Metal1"
    elif change=="sum":
        d["global_route"]["layers"]["Total"]["overflow"]+=1
    elif change=="database":
        d["output_sha256"]["odb"]="9"*64
    elif change=="log":
        d["global_route"]["evidence"]["openroad-globalrouting.log"]="f"*64
    elif change=="nets":
        d["global_route"]["nets"]-=1
    out.write_text(json.dumps(d))
    with pytest.raises(ValueError):
        metal3.fixed_routes(tmp_path)
