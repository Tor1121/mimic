# SPDX-License-Identifier: Apache-2.0
"""Configuration and log controls only. No physical measurements."""
import json

import pytest

import grt_profile as profile
import grt_read as read

BASE = dict(PL_TARGET_DENSITY_PCT=49,OPENROAD_THREADS=5,MACROS={"store":{"lef":["original"]}},
            RUN_IRDROP_REPORT=True,RUN_LVS=True,ERROR_ON_ILLEGAL_OVERLAPS=False)


@pytest.mark.parametrize("name,change",[
    ("original",{}),("iters5",{"GRT_OVERFLOW_ITERS":5}),("iters10",{"GRT_OVERFLOW_ITERS":10}),
    ("ndr-none",{"CTS_APPLY_NDR":"none"}),
])
def test_merged(tmp_path,name,change):
    path=tmp_path/"config_merged.json"
    raw=json.dumps(BASE,separators=(",",":")).encode()
    path.write_bytes(raw)
    target = tmp_path/"run.json"
    profile.prepare(path,name,target)
    assert path.read_bytes()==raw
    if name=="original":
        assert target.read_bytes()==raw
    cfg = json.loads(target.read_bytes())
    assert cfg==BASE|change
    assert profile.identify(cfg)==name
    assert profile.identify(dict(BASE,CTS_APPLY_NDR="half",GRT_OVERFLOW_ITERS=50)|change,resolved=True)==name
    profile.prepare(path,name)
    assert target.read_bytes()==path.read_bytes()
    (tmp_path/"stage.txt").touch()
    assert profile.from_reports(tmp_path)==name
    if change:
        with pytest.raises(ValueError,match="original"):
            profile.prepare(path,"original")


@pytest.mark.parametrize("config",[
    dict(CTS_APPLY_NDR="full"),dict(CTS_APPLY_NDR=None),dict(CTS_APPLY_NDR="off"),
    dict(GRT_OVERFLOW_ITERS=0),dict(GRT_OVERFLOW_ITERS="5"),dict(GRT_OVERFLOW_ITERS=5.),
    dict(CTS_APPLY_NDR="none",GRT_OVERFLOW_ITERS=5),dict(GRT_OVERFLOW_ITERS=True),
])
def test_one_change(config):
    with pytest.raises(ValueError):
        profile.identify(BASE|config)


def test_resolution_checks_both_values():
    with pytest.raises(ValueError):
        profile.identify(BASE|dict(GRT_OVERFLOW_ITERS=10),resolved=True)
    with pytest.raises(ValueError):
        profile.identify(BASE|dict(GRT_OVERFLOW_ITERS=10,CTS_APPLY_NDR="none"),resolved=True)


LOG="""+ global_route -congestion_iterations 5 -verbose -allow_congestion
[INFO GRT-0102] Start extra iteration 1/5
[INFO GRT-0102] Start extra iteration 2/5
[WARNING GRT-0273] Disabled NDR (to reduce congestion) for net: clk
[INFO GRT-0102] Start extra iteration 1/5
[INFO GRT-0096] Final congestion report:
Layer         Resource        Demand        Usage (%)    Max H / Max V / Total Congestion
Metal1              0             0         0.00%             0 / 0 / 0
Metal2            100            60        60.00%             1 / 1 / 4
Metal3            120           105        87.50%             3 / 0 / 9
Metal4            100             5         5.00%             0 / 0 / 0
Total             320           170        53.13%             4 / 1 / 13
[INFO GRT-0018] Total wirelength: 320 um
[INFO GRT-0014] Routed nets: 55
[INFO GRT-0303] Global routing runtime = 01:02:03
"""


def test_local_overflow_even_if_demand_is_smaller_than_resources():
    result=read.log_metrics(LOG,"iters5")
    assert result["layers"]["Metal3"]["overflow"]==9
    assert result["layers"]["Metal3"]["max_h"]==3
    assert result["layers"]["Total"]["overflow"]==13
    assert result["iterations"]==3 and result["rounds"]==[2,1]
    assert result["relaxed"]==["clk"] and result["router_seconds"]==3723
    assert read.seconds("01:02:03.456")==3723.456


@pytest.mark.parametrize("old,new",[
    ("Final congestion report:","Partial"),("Metal3","Metal4"),("0 / 9","0 / 7"),
    ("01:02:03","00:00:00"),("01:02:03","1:77:10"),("320 um","0 um"),
    ("2/5","4/5"),("2/5","2/50"),("Routed nets: 55","incomplete"),
    ("-congestion_iterations 5","-congestion_iterations 50"),(" -allow_congestion",""),
])
def test_malformed_report(old,new):
    with pytest.raises(ValueError):
        read.log_metrics(LOG.replace(old,new),"iters5")


def test_multiple_reports_or_unexpected_relaxation():
    with pytest.raises(ValueError):
        read.log_metrics(LOG+LOG,"iters5")
    full=LOG.replace("/5","/50").replace("iterations 5 ","iterations 50 ")
    with pytest.raises(ValueError,match="Unexpected clock"):
        read.log_metrics(full,"ndr-none")
    result=read.log_metrics("\n".join(x for x in full.splitlines() if "Disabled NDR" not in x),"ndr-none")
    assert result["relaxed"]==[] and result["config"]["GRT_OVERFLOW_ITERS"]==50
