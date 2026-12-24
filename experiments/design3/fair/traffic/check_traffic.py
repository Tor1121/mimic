# SPDX-License-Identifier: Apache-2.0
"""Check VCD decoding, rate bounds and pin-level predictions with no RTL dependency."""
from itertools import product
import pytest

from loaded import completed
from rates import bounds, maximum
from review import edge_trace, frames, replay

TRACE="""$scope module x $end
$var wire 1 v0 \\clk $end
$var wire 4 v1 \\history $end
$var wire 3 v2 \\history [2_0] $end
$upscope $end
$enddefinitions $end
$dumpvars
#0
b001 v2
b0001 v1
$end
b0001 v1
0v0
#2
b0010 v1
1v0
#3
"""


def test_initial_slice(tmp_path):
    file=tmp_path/"x.vcd"
    file.write_text(TRACE)
    r=frames(file)
    assert [s["history"] for s in r]==[1,2]
    assert [s["clk"] for s in r]==[0,1]


@pytest.mark.parametrize("a,b",[
    ("#0","#1"),("#2","#3"),("#3",""),("0v0","0v0\n0v0"),
    ("b001 v2","b010 v2"),("b001 v2\n",""),("b001 v2","b01 v2"),
    ("b0001 v1","b1001 v1"),("0v0","zv0"),("1v0","xv0"),("1v0","1v9"),
    ("1v0\n",""),("0v0",""),("b0010 v1\n",""),("wire 4 v1","wire 4 v2"),
    ("[2_0]",""),("wire 3","wire 4"),
])
def test_reader(tmp_path,a,b):
    file=tmp_path/"x.vcd"
    assert a in TRACE
    file.write_text(TRACE.replace(a,b,1))
    with pytest.raises(ValueError):
        frames(file)


@pytest.mark.parametrize("fault",[None,"same","dwell","phase","filter","sample"])
def test_detected_gap(fault):
    values=[0]*4+[1,1,0,0]*2+[1,1,0]
    hits=[6,10,14]
    s=[dict(sck=v,filter=0,rise=int(i in hits),sample=int(i in hits)) for i,v in enumerate(values)]
    if fault=="same":
        for row in s[-3:]:
            row["rise"]=row["sample"]=row["sck"]=0
    if fault=="dwell":
        s[1]["sck"]=1
    if fault=="phase":
        s[10]["rise"]=0
    if fault=="filter":
        s[3]["filter"]=1
    if fault=="sample":
        s[14]["sample"]=0
    if fault:
        with pytest.raises(ValueError):
            edge_trace(s,2,2)
    else:
        edge_trace(s,2,2)


@pytest.mark.parametrize("q",[4,8,10,12,14,16])
def test_brute_words(q):
    # List every possible sequence of up to eight access classes
    # and its minimum duration. Extra waiting cannot increase cost.
    n=8*q
    best=[0]*(n+1)
    for k in range(1,9):
        for s in product([1,3],repeat=k):
            t=1+sum(q if a==b==1 else 4*q for a,b in zip(s,s[1:]))
            if t<=n:
                best[t]=max(best[t],sum(s))
    for i in range(1,n+1):
        best[i]=max(best[i],best[i-1])
    assert maximum(q,n)==best
    for work,t in bounds()[q]["bounds"].items():
        cost=maximum(q,t)
        assert t-cost[t]==work and t-1-cost[t-1]<work


def test_markers():
    assert completed(0,set())==[99,198,297,396]
    assert completed(0,{0,1,3,4,6,7,99,100})==[99,198,297,396]
    assert completed(0,{2,3,4})==[102,201,300,399]
    assert completed(0,{98,198,298,398})==[100,200,300,400]


@pytest.mark.parametrize("fault",[None,"assumption","repeated","missing","script","solver","vcd","timeout"])
def test_audit(tmp_path,fault):
    script="sat -seq 7 -prove-asserts -verify -dump_vcd start.vcd\n"
    line="Import proof for assert: startup\n"
    lines=line*7
    end="SAT proof finished - no model found: SUCCESS!\n"
    if fault=="missing":
        lines=line*6
    if fault=="repeated":
        lines+=line
    if fault=="assumption":
        lines+="Import constraint from assume cell: fake\n"
    if fault=="solver":
        end=""
    if fault=="timeout":
        end+="Timeout\n"
    if fault=="vcd":
        (tmp_path/"start.vcd").write_text(TRACE)
    (tmp_path/"startup.log").write_text(lines+end)
    (tmp_path/"startup.ys").write_text(script if fault!="script" else "")
    if fault:
        with pytest.raises(ValueError):
            replay(tmp_path,"startup",script)
    else:
        assert replay(tmp_path,"startup",script)==lines+end
