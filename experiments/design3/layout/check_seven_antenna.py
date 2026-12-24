# SPDX-License-Identifier: Apache-2.0
"""Verify the antenna sequence and all clock inputs before and after repair."""
import gzip
from hashlib import sha256
import json
import re

from check_clock_loads import ROOT,read
from routing import clock_loads


KEY="groups8-m1-s7"
PREFIX="e1-49-"+KEY
STAGE=json.loads(gzip.decompress((ROOT/(PREFIX+"-antenna.json.gz")).read_bytes()))[KEY]


def test_antenna_repair():
    route=json.loads((ROOT/(PREFIX+"-route.json")).read_bytes())
    assert all(route["stages"][-1]["views"][k]==v for k,v in STAGE["before"].items())
    reports=STAGE["logs"]
    for r in reports.values():
        assert sha256(r["text"].encode()).hexdigest()==r["sha256"]
    for key,n in [("initial",44),("repeat",0)]:
        for name in ("pin","net"):
            assert re.findall(r"Found (\d+) "+name+" violations",reports[key]["text"])==[str(n)]
    log=reports["repair"]["text"]
    assert [int(k) for k in re.findall(r"Found (\d+) antenna violations",log)]==STAGE["rounds"]==[44,36,21,4,0]
    for term,n in [("jumpers",28),("diodes",47)]:
        assert sum(int(k) for k in re.findall(r"Inserted (\d+) "+term,log))==n==STAGE[term]


def test_antenna_repairs_leave_clocks_alone():
    assert STAGE["before"]["nl"]==STAGE["after"]["nl"]
    assert STAGE["before"]["odb"]!=STAGE["after"]["odb"]
    ref=read("s7")
    for phase,endpoint in (("global","before"),("antenna","after")):
        label="s7-"+phase
        data=read(label)
        assert all(data["source"][k]==STAGE[endpoint][k] for k in ("odb","nl"))
        assert data["db"]==ref["db"]
        counts=clock_loads.check_logs(data["db"],data["fanout"])
        assert counts==data["counts"]==ref["counts"]
        assert (counts["clocks"],counts["maximum"],counts["diodes"],counts["violations"])==(763,8,0,0)
        pins=json.loads(gzip.decompress((ROOT/f"e1-49-clock-pins-{label}.json.gz").read_bytes()))
        assert pins["source"]==data["source"] and pins["proposed"]=={}
