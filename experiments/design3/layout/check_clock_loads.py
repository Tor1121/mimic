# SPDX-License-Identifier: Apache-2.0
"""Actual loads and limits on the saved 49% trees, not the CTS size message."""
import gzip
from hashlib import sha256
import json
from pathlib import Path

import pytest

from check_group_layers import config
import clock_compare as ct
import dev4
import grt_profile as profiles
from routing import clock_loads


ROOT = Path(__file__).parent/"routing"
BASE = dev4.load(ROOT/"e1-49-groups8-m1.json")


def read(name):
    raw = gzip.decompress((ROOT/f"e1-49-clock-loads-{name}.json.gz").read_bytes())
    return json.loads(raw)


@pytest.mark.parametrize("name,n,peak,at,leaf,over",[
    ("ndr-none",598,19,50,10,106),
    ("groups8-m1",556,18,45,5,106),
    ("auto",556,18,45,5,106),
    ("s8",745,8,173,133,0),
    ("s7",763,8,42,2,0),
])
def test_opensta_and_odb(name,n,peak,at,leaf,over):
    d=read(name)
    data=clock_loads.check_logs(d["db"],d["fanout"])
    assert data==d["counts"]
    assert d["source"]["tcl"]==clock_loads.SCRIPT
    assert (data["clocks"],data["maximum"],data["at_limit"],data["leaf_at_limit"],
            data["violations"])==(n,peak,at,leaf,over)
    assert sum(data["histogram"].values())==n
    assert sum(v for k,v in data["histogram"].items() if int(k)>8)==over
    assert data["diodes"]==0
    if d["stage"]=="after-global-repair":
        hashes=dev4.load(ROOT/f"e1-49-{name}-repair.json")["output_sha256"]
        assert all(hashes[k]==d["source"][k] for k in ("nl","odb"))
    else:
        assert d["stage"]=="after-cts"
        assert all(d["source"][k]==d["outputs"][k] for k in ("nl","odb","def"))
        assert d["fanout_typ"]==over


@pytest.mark.parametrize("name,buffers,cells,area,measured",[
    ("auto",506,38741,561751,[5.722700,-0.492691,0.687332,-0.483156]),
    ("s8",696,38962,567735,[5.714804,-0.494897,0.689545,-0.515502]),
    ("s7",714,39011,568609,[5.707157,-0.498198,0.686036,-0.515409]),
])
def test_placement_and_typical_timing(name,buffers,cells,area,measured):
    d=read(name)
    ref=read("auto")
    assert d["inputs"]==ref["inputs"]
    for field in ("odb","sdc","nl"):
        assert d["inputs"][field]==BASE["outputs"]["detailedplacement"][field]
        assert ref["outputs"][field]==BASE["outputs"]["cts"][field]
    assert d["version"]==dev4.VERSION and d["pdk"]==dev4.identify()["pdk"]
    assert d["src"]==BASE["src"] and d["requested"]==49
    assert d["corner"]=="nom_typ_1p20V_25C"
    assert (d["cells"],d["area"])==(cells,area)
    assert d["cts"].splitlines()[:4]==[
        "Total number of Clock Roots: 42.",
        f"Total number of Buffers Inserted: {buffers}.",
        f"Total number of Clock Subnets: {buffers}.",
        "Total number of Sinks: 2820."]
    term="" if name=="auto" else " -sink_clustering_size "+name[-1]
    assert d["command"]==ref["command"].replace(" -sink_clustering_enable",term+" -sink_clustering_enable")
    assert d["command"].endswith(" -apply_ndr none")
    values=[]
    for key in ("ws.max","ws.min","skew.max","skew.min"):
        r=d["reports"][key+".rpt"]
        text=r["text"]
        assert sha256(text.encode()).hexdigest()==r["sha256"]
        assert "Writing metric " in text and d["corner"]+": "+str(r["metric"]) in text
        if key.startswith("skew."):
            terms=ct.parse_skew(text,d["corner"],"setup" if key=="skew.max" else "hold")
            assert abs(terms["skew"]-r["metric"])<1e-6
        values.append(round(r["metric"],6))
    assert values==measured


def test_limits_and_boundary_checks():
    log=read("auto")
    raw,sta=log["db"],log["fanout"]
    first=next(r for r in sta.splitlines() if r.endswith("(VIOLATED)"))
    net=next(r for r in raw.splitlines() if r.startswith("Clock clknet_leaf_0_clk_regs "))
    assert " 14 0 0 1 " in net
    for a,b in ((raw,sta.replace(first,"")),(raw,sta+first+"\n"),
                (raw,sta.replace(first,first.replace(" 8 "," 9 "))),
                (raw.replace(net,net.replace(" 14 "," 15 ")),sta),
                (raw.replace("Control 1","Control 0"),sta),(raw+net+"\n",sta),
                (raw.replace("Clock clk ","Clock other "),sta),
                (raw,sta+"\nError: incomplete")):
        with pytest.raises(ValueError):
            clock_loads.check_logs(a,b)


@pytest.mark.parametrize("size",[7,8])
def test_limited_tree_changes_only_size(tmp_path,size):
    resolved=config(tmp_path)
    base=dev4.load(tmp_path/"groups8-m1")
    profile=f"groups8-m1-s{size}"
    profiles.prepare(tmp_path/"base.json",profile,tmp_path/profile)
    key={"CTS_SINK_CLUSTERING_SIZE":size}
    trial=dev4.load(tmp_path/profile)
    assert trial==base|key
    assert profiles.identify(trial)==profile
    dev4.validate(trial,classify=True)
    final=resolved|key|dict(CTS_SINK_CLUSTERING_ENABLE=True,MAX_FANOUT_CONSTRAINT=10,
                             CTS_SINK_CLUSTERING_MAX_DIAMETER=None)
    assert profiles.identify(final,resolved=True)==profile
    dev4.validate(final,classify=True,resolved=True)
    for edit in (dict(CTS_SINK_CLUSTERING_ENABLE=False),dict(CTS_SINK_CLUSTERING_SIZE="8"),
                 dict(CTS_SINK_CLUSTERING_SIZE=9),dict(CTS_SINK_CLUSTERING_SIZE=8.0),
                 dict(CTS_SINK_CLUSTERING_MAX_DIAMETER=10),dict(MAX_FANOUT_CONSTRAINT=11),
                 dict(RUN_LVS=False),dict(RUN_IRDROP_REPORT=False),dict(CTS_APPLY_NDR="half"),
                 dict(RT_CLOCK_MIN_LAYER="Metal1"),dict(RUN_ANTENNA_REPAIR=False),
                 dict(ERROR_ON_TR_DRC=False),dict(ERROR_ON_PDN_VIOLATIONS=False)):
        with pytest.raises(ValueError):
            dev4.validate(final|edit,classify=True,resolved=True)
