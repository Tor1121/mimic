# SPDX-License-Identifier: Apache-2.0
"""Saved route trace and independent OpenDB/STA fanout checks on frozen E1."""
import gzip
from hashlib import sha256
import json
import re

import pytest

from check_clock_loads import ROOT,read
from check_signal_probe import stored
from routing import repair_targets
from routing.clock_loads import SCRIPT,check_logs


TRACE=stored("-electrical.log.gz")
METRICS=json.loads(stored("-trial-metrics.json.gz"))
FIRST="clknet_leaf_0_clk_regs"


def test_planner_printed_all_three_corners():
    assert sha256(TRACE).hexdigest()=="395b4c6d1bf39269799bdadf489cd3ea8a1d06b58c9869e13dca038b24a91601"
    assert repair_targets.trace(b"preamble\n"+TRACE+b"done\n")==TRACE
    order,records,leaves=repair_targets.targets(TRACE,METRICS)
    assert len(order)==117 and order[0]==FIRST and order[109]=="net15343"
    for name,clock in leaves.items():
        assert len(clock)==109 and sorted(clock)==order[:109]
        assert clock==leaves["nom_typ_1p20V_25C"]
        assert all(r["limit"]==8 and r["diodes"]==0 for r in clock.values())
        assert clock[FIRST]["pins"]==["clkbuf_leaf_0_clk_regs/X"]
        assert clock[FIRST]["actual"]==12
        assert {r["actual"] for r in clock.values()}==set(range(10,20))
        remaining=records[name]["fanout","net15343"]
        assert (remaining["limit"],remaining["actual"],remaining["diodes"])==(8,10,3)
    assert sum(k=="slew" for k,n in records["nom_slow_1p08V_125C"])==7


@pytest.mark.parametrize("old,new",[
    (b"12/8  0 diodes  clkbuf_leaf_0",b"12/8  0 diodes  clkbuf_leaf_1"),
    (b"110 fanout",b"109 fanout"),
    (b"  fanout clknet",b"  UNKNOWN clknet"),
    (b", _42920_/A",b""),
])
def test_changed_trace_cannot_supply_the_same_counts(old,new):
    assert old in TRACE
    with pytest.raises(ValueError):
        repair_targets.targets(TRACE.replace(old,new,1),METRICS)


@pytest.mark.parametrize("key,count,first_load",[
    ("groups8-m1",106,14),("ndr-none",106,11),("auto",106,14),("s7",0,0)])
def test_frozen_pin_mapping_matches_the_database(key,count,first_load):
    data=read(key)
    pins=json.loads(gzip.decompress((ROOT/f"e1-49-clock-pins-{key}.json.gz").read_bytes()))
    assert pins["source"]==data["source"]
    assert pins["planner"]["src/mimic_repair.tcl"]==pins["source"]["tcl"]==SCRIPT
    assert check_logs(data["db"],data["fanout"])["violations"]==count
    rows=pins["proposed"]
    assert list(rows)==sorted(rows) and len(rows)==count
    clocks={a[1]:[a[-1],8,int(a[2]),int(a[3])] for a in map(str.split,data["db"].splitlines())
            if a[0]=="Clock" and int(a[2])>8}
    assert clocks==rows
    hits=re.findall(r"^(\S+)\s+8\s+(\d+)[^\n]*\(VIOLATED\)$",data["fanout"],re.M)
    assert {p:int(v) for p,v in hits}=={p:v for p,limit,v,diodes in rows.values()}
    if count:
        assert next(iter(rows))==FIRST
        assert rows[FIRST]==["clkbuf_leaf_0_clk_regs/X",8,first_load,0]
        assert "Control 1 expected a routed internal signal on "+FIRST in data["db"]
    else:
        assert "Control " not in data["db"]
