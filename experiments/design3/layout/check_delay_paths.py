# SPDX-License-Identifier: Apache-2.0
"""The two timing stages use matching pins but can have different paths."""
import csv
from collections import Counter
from decimal import Decimal
import gzip
import json
from zipfile import ZipFile

import pytest

from routing import mid
import delay_paths as d


def read(choice):
    return gzip.decompress((d.HERE/(d.PREFIX+choice+"-estimate.log.gz")).read_bytes())


def budget():
    return gzip.decompress((d.HERE/(d.PREFIX+"budget-count.log.gz")).read_bytes()).decode().splitlines()


@pytest.mark.parametrize("choice,index",[("fast",3),("slow",2)])
def test_direct_queries(choice,index):
    rows=d.read(read(choice),choice)
    control={a[1]:float(a[index]) for line in budget() if (a:=line.split())[0]=="Endpoint"}
    assert {k+"/D":r["slack_ns"] for k,r in rows["register"].items()}==control
    original=d.original(choice)
    paths=original["paths"][d.END[choice][1]]
    assert len(set(control)&set(paths))==(20 if choice=="slow" else 0)
    for pin in set(control)&set(paths):
        assert paths[pin][0]==control[pin]
    assert len(control)==20 and len(rows["delay"])==38
    assert all(g in r["delay_ns"] for g,r in rows["delay"].items())


def test_direct_hold_risk():
    raw=read("fast")
    assert mid.digest(raw)=="a6585eb53b8688d36a1e9ac6ca90e2ec873ce39e08bb5390605c2ba31d3c590e"
    rows=d.read(raw,"fast")
    risk={g:round(row["slack_ns"]-row["delay_ns"][g],6) for g,row in rows["delay"].items()}
    assert {g:v for g,v in risk.items() if v<.15}=={
        "hold20774":.103723,"hold20812":.045734,"hold21189":.067405,"hold21283":.123990}
    assert sum(v<.30 for v in risk.values())==16
    assert rows["delay"]["hold20812"]["end"]=="_52588_/D"
    assert rows["register"]["_51370_"]["slack_ns"]==.542553
    assert rows["register"]["_51370_"]["launch"]=="u_core.g_sm[3].pc[3]"


def test_extracted_hold_exposure():
    data=json.loads((d.HERE/(d.PREFIX+"paths.json")).read_bytes())
    fast=d.read(read("fast"),"fast")["delay"]
    measured={g:(r["end"],round(r["slack_ns"]-r["delay_ns"][g],6))
              for r in data["paths"]["min"].values() for g in r["delay_ns"] if g in fast}
    assert len(measured)==6
    assert {g:v for g,v in measured.items() if v[1]<.15}=={
        "hold20812":("_52533_/D",.124543),"hold21189":("_51884_/D",.085937)}
    assert [g for g,(end,_) in measured.items() if fast[g]["end"]!=end]==["hold20812"]


def split_path(raw):
    """Separate cell delays from the delay to each input at printed precision."""
    row=d.path_record(raw)
    lines=raw.decode().split("data arrival time")[0].splitlines()
    launch,=[i for i,s in enumerate(lines) if " "+row["start"]+"/CLK (" in s]
    elapsed=Decimal(lines[-1])-Decimal(lines[launch].split()[2])
    delay=Counter()
    outputs={}
    for line in lines[launch+1:-1]:
        f=line.split()
        if len(f)==2 and f[-1]=="(net)":
            continue
        assert len(f) in (6,8) and f[-1].startswith("(sg13cmos5l_") and f[-3] in ("^","v")
        kind="wire"
        if len(f)==8:
            name=f[-2].split("/")[0]
            assert name not in outputs
            outputs[name]=(f[-1][1:-1],float(f[1]),float(f[-5]))
            if name==row["start"]:
                kind="Q"
            elif "dlygate" in f[-1]:
                kind="delay"
            else:
                kind="buffer" if "_buf_" in f[-1] else "logic"
        delay[kind]+=Decimal(f[-5])
    assert abs(sum(delay.values())-elapsed)<Decimal(".000030")
    assert float(delay["delay"])==row["total_delay_ns"]
    return elapsed,outputs,{k:float(v) for k,v in delay.items()}


def test_worst_slow_path():
    report=read("slow")
    assert mid.digest(report)=="ffb676914a0d0ee8e914f3db35fa1e3748fead86c939f7124ff695bd1d5d70f0"
    raw=report.split(b"Begin register _51370_\n")[1].split(b"End register _51370_")[0]
    a,early,estimate=split_path(raw)
    with ZipFile(d.HERE/(d.PREFIX+"paths.zip")) as z:
        b,late,extracted=split_path(z.read("max/_51370_.rpt"))
    assert len(early)==53 and list(early)==list(late)
    assert sum("_buf_" in cell for cell,_,_ in early.values())==11
    assert (a,b)==(Decimal("18.074384"),Decimal("20.368620"))
    assert estimate==dict(Q=.329800,delay=5.022589,buffer=3.241423,logic=9.369531,wire=.111042)
    assert extracted==dict(Q=.373607,delay=5.237567,buffer=3.952990,logic=10.584690,wire=.219762)
    assert early["wire15843"][1:]==(.036633,.261335)
    assert late["wire15843"][1:]==(.076520,.397520)
    changes={k:(v[0],late[k][0]) for k,v in early.items() if late[k][0]!=v[0]}
    sizes=json.loads(mid.raw(d.HERE/(d.PREFIX+"repairs.json")))["MIMIC_REPAIR_SIZES"]
    plan={k:(old,new) for k,old,new in zip(sizes[::3],sizes[1::3],sizes[2::3])}
    assert len(changes)==4 and changes=={k:plan[k] for k in early.keys() & plan.keys()}


def test_match_pins_before_comparing_cells():
    raw=read("slow")
    same=Counter()
    with ZipFile(d.HERE/(d.PREFIX+"paths.zip")) as z:
        for name in d.queries()["register"]:
            key=("register "+name+"\n").encode()
            p=raw.split(b"Begin "+key)[1].split(b"End "+key)[0]
            q=z.read("max/"+name+".rpt")
            _,early,_=split_path(p)
            _,late,_=split_path(q)
            same[next(iter(early))==next(iter(late)),list(early)==list(late)]+=1
    assert same=={(True,True):7,(True,False):12,(False,False):1}


def test_tsv():
    rows={c:d.read(read(c),c) for c in d.END}
    report=d.comparison(rows)
    assert (d.HERE/(d.PREFIX+"estimates.tsv")).read_bytes()==report
    table=list(csv.DictReader(report.decode().splitlines(),delimiter="\t"))
    assert len(table)==40
    assert all(x["estimated_slack_ns"] for x in table)
    assert sum(bool(x["extracted_slack_ns"]) for x in table if x["check"]=="setup")==20
    assert sum(bool(x["extracted_slack_ns"]) for x in table if x["check"]=="hold")==5
    assert all(x["extracted_launch"] or not x["extracted_slack_ns"] for x in table)


def test_missing_duplicate_or_wrong_corner():
    raw=read("fast")
    with pytest.raises(ValueError,match="Wrong or missing path"):
        d.read(raw,"slow")
    with pytest.raises(ValueError,match="Expected delay"):
        d.read(raw.replace(b"Begin delay",b"Wrong delay",1),"fast")
    with pytest.raises(ValueError,match="Trailing query"):
        d.read(raw+raw,"fast")
    with pytest.raises(ValueError,match="propagated clock"):
        d.read(raw.replace(b"clk 0 1",b"clk 0 0",1),"fast")
