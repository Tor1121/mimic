# SPDX-License-Identifier: Apache-2.0
"""Reconcile *all* observed fanout failures, including signal loads, after resizing."""
from collections import Counter
import gzip
from hashlib import sha256
import json
import re

import pytest

from check_clock_loads import ROOT,read
from check_seven_antenna import STAGE,PREFIX
import grt_read
from routing import clock_loads,repair_cells


AFTER=read("s7-resized")
REPAIR=json.loads((ROOT/(PREFIX+"-repair.json")).read_bytes())


def test_global_repair():
    doc=REPAIR
    assert doc["input_sha256"]==STAGE["after"]
    raw=gzip.decompress((ROOT/(PREFIX+"-repair.log.gz")).read_bytes())
    assert sha256(raw).hexdigest()==doc["log_sha256"]
    result=grt_read.repair_log(raw.decode(),"groups8-m1-s7",finished=True)
    assert all(v==doc[k] for k,v in result.items())
    assert [(r["router_seconds"],r["layers"]["Metal3"]["overflow"],r["layers"]["Total"]["overflow"],
             r["nets"],r["wire_um"]) for r in result["completed"]]==[
        (835,1832,2265,43762,4723228),(796,1328,1687,43849,4589049)]
    assert all(r["rounds"]==[50] and not r["relaxed"] for r in result["completed"])
    guides=json.loads((ROOT/(PREFIX+"-guides.json")).read_bytes())
    assert guides["log_sha256"]==doc["log_sha256"]
    assert guides["odb_sha256"]==doc["output_sha256"]["odb"]
    assert guides["log_capped"] and guides["warnings"]==1000 and guides["pins"]==guides["nets"]==47
    assert guides["positive_area_by_layer"]=={"Metal4":16,"Metal2":31} and not guides["without_overlap"]
    cells=json.loads(gzip.decompress((ROOT/(PREFIX+"-repair-cells.json.gz")).read_bytes()))
    assert cells["log"]==doc["log_sha256"] and cells["cell_lef"]==repair_cells.CELLS
    for key,view in [("in","input_sha256"),("out","output_sha256")]:
        assert all(cells["step_sha256"][key][k]==v for k,v in doc[view].items())
    assert cells["reported_hold"]==repair_cells.counter(raw,4)==4
    assert cells["before"]==43929 and cells["after"]==44016
    assert Counter(cells["inserted"].values())==cells["counts"]=={repair_cells.HOLD:87}
    assert not cells["resized"] and cells["area_delta_um2"]==1420.6752


def test_explain_the_clock_only_mismatch():
    assert AFTER["attempt_error"]=="ValueError: DB and STA fanout violations differ"
    with pytest.raises(ValueError,match="DB and STA fanout violations differ"):
        clock_loads.check_logs(AFTER["clock_db"],AFTER["fanout"])
    assert AFTER["clock_db"]==read("s7-antenna")["db"]
    assert AFTER["source"]["tcl"]==clock_loads.SCRIPT
    assert AFTER["script_sha256"]==sha256((ROOT/"fanout_all.tcl").read_bytes()).hexdigest()
    assert all(AFTER["source"][k]==REPAIR["output_sha256"][k] for k in ("odb","nl"))
    data=AFTER["all_db"].splitlines()
    assert [x for x in data if x.startswith("Summary ")]==["Summary CLOCK 763 8","Summary SIGNAL 43087 10"]
    assert [x for x in data if x.startswith("Excess ")]==["Excess SIGNAL net15985 10"]
    hits=[line.split() for line in AFTER["fanout"].splitlines() if "(VIOLATED)" in line]
    assert hits==[["wire15985/X","8","10","-2","(VIOLATED)"]]
    assert AFTER["driver"]=="wire15985/X" and AFTER["net"]=="net15985"
    assert all("wire15985/X" not in row for row in AFTER["clock_db"].splitlines())


def test_net_history_and_original_proposal():
    db=AFTER["definitions"]
    assert db["before"]["sha256"]==read("s7-global")["source"]["def"]
    assert db["diodes"]["sha256"]==read("s7-antenna")["source"]["def"]
    assert db["after"]["sha256"]==AFTER["source"]["def"]
    assert db["after"]["row"]==db["diodes"]["row"]
    pins={}
    for k,d in db.items():
        assert d["row"].strip().startswith("- net15985 ") and d["row"].endswith("+ USE SIGNAL ;")
        pins[k]={i+"/"+p for i,p in re.findall(r"\( (\S+) (\S+) \)",d["row"])}
    assert sorted(pins["after"])==AFTER["netlist_pins"] and len(pins["before"])==8
    assert pins["before"]<pins["after"] and AFTER["diodes"]==3
    diode_pins=pins["after"]-pins["before"]
    assert diode_pins=={f"ANTENNA_{n}/A" for n in (24,25,26)}
    rows=[line.split() for line in AFTER["all_db"].splitlines()]
    coords={pin:(int(x),int(y)) for tag,_,io,pin,cell,x,y in (r for r in rows if r[0]=="Terminal")}
    driver,=[r[3] for r in rows if r[0]=="Terminal" and r[2]=="OUTPUT"]
    assert driver==AFTER["driver"] and set(coords)==pins["after"]
    loads=[pin for pin in coords if pin!=driver]
    def distance(p,q):
        x,y=coords[p]
        u,v=coords[q]
        return abs(x-u)+abs(y-v)
    anchor=max((p for p in loads if p not in diode_pins),key=lambda p:distance(p,driver))
    ranked=sorted(loads,key=lambda p:-1 if p==anchor else distance(p,anchor))
    choice,=[r for r in rows if r[0]=="Proposed"]
    assert choice[:4]==["Proposed","net15985","6","5"]
    assert choice[6:]==ranked[:5] and len(set(choice[6:])&diode_pins)==2
    assert len(loads)-len(choice[6:])+1==6
