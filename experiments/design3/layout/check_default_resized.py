# SPDX-License-Identifier: Apache-2.0
"""Both clock rules on a common E1 placement, through post-global timing repair."""
from base64 import b64decode
import gzip
from hashlib import sha256
import json
import re

import pytest

import check_estimates
import check_repair_cells
import clock_compare
from routing import clock_spans, metal3


def saved(name, suffix):
    return json.loads((metal3.HERE/f"e1-49-{name}{suffix}.json").read_bytes())


def test_physical_inputs_and_costs():
    a,b = (saved(k,"") for k in ("original","ndr-none"))
    for k in ("version","pdk","requested","src","placed_sha256"):
        assert a[k] == b[k]
    assert a["requested"]==49
    d,n = (saved(k,"-repair") for k in ("original","ndr-none"))
    assert [d["step_seconds"],d["cpu_seconds"]]==[40449.414,44303.228]
    for base,repair,name,elapsed in ((a,d,"original",54760),(b,n,"ndr-none",1583)):
        routes = [base["trials"][name],*repair["completed"]]
        assert len(routes)==3 and sum(r["router_seconds"] for r in routes)==elapsed
        assert all(r["config"]==base["trials"][name]["config"] for r in routes)
        assert all(r["config"]["GRT_OVERFLOW_ITERS"]==50 for r in routes)
    before,after = d["completed"]
    assert [(r["router_seconds"],r["wire_um"],r["nets"],len(r["relaxed"]),
             r["layers"]["Metal3"]["overflow"],r["layers"]["Total"]["overflow"])
            for r in (before,after)]==[(24841,4774528,43889,58,34996,35373),
                                      (15540,4724092,43985,58,32251,32628)]
    assert len(set(before["relaxed"]) & set(after["relaxed"]))==56
    assert before["iteration_messages"]["starts_at_least"]==1006
    assert after["iteration_messages"]["inherited"] and after["iteration_messages"]["starts_shown"]==0
    check_repair_cells.test_assigned_area_change("original",0,82,14,33,798,66)


def test_default_pins_and_clocks():
    post=saved("original","-repair")
    data=saved("original","-guides")
    raw=gzip.decompress((metal3.HERE/"e1-49-original-repair.log.gz").read_bytes())
    assert data["log_sha256"]==post["log_sha256"]==sha256(raw).hexdigest()
    assert data["odb_sha256"]==post["output_sha256"]["odb"]
    hits=re.findall(r"Missing route to pin (\S+) in net (\S+)\.",raw.decode())
    assert len(hits)==data["warnings"]==1000 and data["log_capped"]
    assert len({p for p,_ in hits})==data["pins"]==334
    assert len({n for _,n in hits})==data["nets"]==157
    assert data["positive_area_by_layer"]=={"Metal1":334} and not data["without_overlap"]
    assert raw.count(b"[WARNING RSZ-0064] Unable to repair all hold checks within margin.")==1
    assert clock_spans.resized("original")==dict(nets=598,before=13446,after=13506,
            spans_equal=308,layers_equal=294,boxes_equal=157,different_sinks=[])


def test_where_excess_changed():
    rows={r["id"]:r for r in metal3.records()}
    original,ordinary=metal3.resized([rows[k] for k in ("original","ndr-none")])
    before,x,y=(b64decode(r["excess"]) for r in (rows["original"],original,ordinary))
    assert (original["m3"],ordinary["m3"])==(32251,32151)
    assert len(x)==len(y)==239*98
    assert (sum(x),sum(v>0 for v in x),max(x))==(32251,11919,10)
    assert sum(abs(a-b) for a,b in zip(before,x,strict=True))==4494
    assert sum(a!=b for a,b in zip(x,y,strict=True))==9301
    for threshold,a,b,c in [(1,11919,10768,10035),(8,9,91,0),(10,2,32,0)]:
        assert (sum(v>=threshold for v in x),sum(v>=threshold for v in y))==(a,b)
        assert sum(min(v,w)>=threshold for v,w in zip(x,y,strict=True))==c


def test_typical_estimates_only():
    a,b=[check_estimates.read(k,"after-global")["reports"] for k in ("original","ndr-none")]
    for key,expected,delta in [("ws.max",5.695819,.199505),("ws.min",.408945,.028778),
                               ("skew.max",.795693,.031390),("skew.min",-.779174,-.114555)]:
        x,y=[p[key+".rpt"] for p in (a,b)]
        assert x["metric"]==pytest.approx(expected,abs=0.0000005)
        assert y["metric"]-x["metric"]==pytest.approx(delta,abs=0.0000005)
        if key.startswith("skew"):
            left,right=[clock_compare.clock_pins(z["text"]) for z in (x,y)]
            assert (left["source"]==right["source"])==(key=="skew.min")
            assert (left["target"]==right["target"])==(key=="skew.max")
