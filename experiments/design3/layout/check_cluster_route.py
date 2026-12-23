# SPDX-License-Identifier: Apache-2.0
"""Track the seven-sink experiment from the same E1 placement through routing."""
import gzip
from hashlib import sha256
import json

import pytest

import clock_compare as clocks
from check_clock_loads import ROOT, read
import dev4


HOLD=json.loads(gzip.decompress((ROOT/"e1-49-clock-cluster-hold.json.gz").read_bytes()))


@pytest.mark.parametrize("key,n,area,over,expected",[
    ("auto",4843,640835,106,[5.528406,0.565843,0.687315,-0.483156]),
    ("s7",4870,648135,0,[5.525269,0.569916,0.686036,-0.515409])
])
def test_after_hold_repair(key,n,area,over,expected):
    row=HOLD[key]
    before=read(key)
    assert row["inputs"]==before["outputs"] and row["outputs"]["sdc"]==before["outputs"]["sdc"]
    for k in ("corner","profile","version","pdk","src","requested"):
        assert row[k]==before[k]
    assert row["stage"].endswith("-openroad-stamidpnr-2")
    assert row["cells"]==before["cells"]+n
    assert (row["inserted"],row["area"],row["fanout_typ"])==(n,area,over)
    if key=="auto":
        assert row["outputs"]==dev4.load(ROOT/"e1-49-groups8-m1-route.json")["input_sha256"]
    values=[]
    for k in ("ws.max","ws.min","skew.max","skew.min"):
        report=row["reports"][k+".rpt"]
        text=report["text"]
        assert sha256(text.encode()).hexdigest()==report["sha256"]
        assert "Writing metric " in text and row["corner"]+": "+str(report["metric"]) in text
        if k.startswith("skew."):
            terms=clocks.parse_skew(text,row["corner"],"setup" if k=="skew.max" else "hold")
            assert abs(terms["skew"]-report["metric"])<1e-6
        values.append(round(report["metric"],6))
    assert values==expected


def test_seven_sink_route_handover():
    import grt_read

    path=ROOT/"e1-49-groups8-m1-s7-route.json"
    row=dev4.load(path)
    assert row["from_cts"]==HOLD["s7"]["inputs"]
    for key in ("version","requested","pdk","src","profile"):
        assert row[key]==HOLD["s7"][key]
    resize,typical,route=row["stages"]
    assert resize["state_out"]==typical["state_in"]
    assert typical["state_out"]==route["state_in"]
    assert resize["views"]==typical["views"]
    for key,h in HOLD["s7"]["outputs"].items():
        assert typical["views"][key]==h
    raw=gzip.decompress(path.with_suffix(".log.gz").read_bytes())
    result=row["global_route"]
    evidence=result["evidence"]
    assert evidence["openroad-globalrouting.log"]==sha256(raw).hexdigest()
    for key in ("state_in","state_out"):
        assert route[key]==evidence[key+".json"]
    actual=grt_read.log_metrics(raw.decode(),row["profile"])
    assert all(result[k]==v for k,v in actual.items())
    assert actual["rounds"]==[50] and not actual["relaxed"]
    assert actual["config"]["CTS_SINK_CLUSTERING_SIZE"]==7
    assert [actual["layers"][k]["overflow"] for k in ("Metal1","Metal2","Metal3","Metal4","Total")]==[
        282,8,1227,33,1550]
    assert (actual["router_seconds"],actual["wire_um"],actual["nets"])==(710,4597473,43762)
