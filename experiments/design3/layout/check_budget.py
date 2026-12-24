# SPDX-License-Identifier: Apache-2.0
"""The timing windows use the same guides, not a second physical route."""
import gzip
from collections import Counter
from decimal import Decimal
import json

import pytest

from routing import budget as b
from routing.mid import digest


def archive(choice):
    return gzip.decompress((b.HERE/(b.TAG+"budget-"+choice+".log.gz")).read_bytes())


def window(raw, name="before"):
    start = "Window begin "+name+"\n"
    end = "Window end "+name+"\n"
    log = raw.decode()
    assert log.count(start)==log.count(end)==1
    lines = iter(log.split(start)[1].split(end)[0].splitlines())
    slack,setup,hold = next(lines).split()
    assert slack=="Slacks"
    pins={}
    for _ in range(20):
        what,pin,late,early = next(lines).split()
        assert what=="Endpoint" and pin not in pins
        pins[pin]=(float(late),float(early))
    assert list(pins)==b.targets()
    samples={}
    for i,(mode,expected) in enumerate([("max",setup),("min",hold)]):
        assert next(lines)=="Path count "+mode+" 4000"
        selected={}
        for _ in range(4000):
            what,arc,pin,value = next(lines).split()
            assert what=="Limit" and arc==mode and pin not in selected
            selected[pin]=float(value)
        assert sum(p.endswith("/RESET_B") for p in selected)==2000
        assert min(selected.values())==float(expected)
        for key in pins.keys() & selected.keys():
            assert selected[key]==pins[key][i]
        samples[mode]=selected
    title,*numbers=next(lines).split()
    assert title=="Electrical" and len(numbers)==3
    title,*counts=next(lines).split()
    assert title=="Cells" and len(counts)==len(set(counts[::2]))*2
    assert not list(lines)
    return dict(pins=pins, **samples, cells={k:int(v) for k,v in zip(counts[::2],counts[1::2])},
                electrical=tuple(map(int,numbers)))


def test_control():
    raw = archive("count")
    assert digest(raw)=="162fcc27c47c753af82097c3f3aa8ff63aad94ecb872ad23a0c936226843b22d"
    data = window(raw)
    assert data["electrical"]==(1,0,0)
    assert sum(data["cells"].values())==44016
    assert data["cells"]["sg13cmos5l_dlygate4sd3_1"]==4957
    assert [sum(v<t for v in data["max"].values()) for t in (1.20,2.00,3.20)]==[0,17,55]
    assert [sum(v<t for v in data["min"].values()) for t in (.15,.25,.30)]==[4,141,459]
    inside = {pin for pin,slack in data["max"].items() if slack<3.20}
    assert set(data["pins"]) < inside
    assert all(pin.endswith("/D") for pin in inside)
    assert {pin:v for pin,v in data["min"].items() if v<.25 and not pin.endswith("/D")}=={
        "u_core.g_sm[2].u_sm.u_x_gate/GATE":.242521}


def test_control_agrees_with_independent_timing():
    data = window(archive("count"))
    views = json.loads((b.HERE/(b.TAG+"views.json")).read_bytes())["state_in"]
    orig = json.loads(b.mid.raw(b.HERE/"e1-49-after-clustering.json"))
    for mode,corner in (("max",b.mid.CORNERS[1]),("min",b.mid.CORNERS[0])):
        row, = [r for r in orig["rows"] if r["corner"]==corner and r["views"]["odb"]==views["odb"]]
        assert row["views"]=={k:views[k] for k in ("odb","nl","sdc")}
        paths = row["paths"][mode]
        assert len(paths)==2000
        assert all(data[mode][pin]==slack for pin,(slack,_) in paths.items())


def test_native_control():
    log=archive("1.2")
    assert log.startswith(archive("count"))
    assert digest(log)=="664a7d46b6d989a96c972840a649f00cffb6cc3e2739145404beb3c4b878419c"
    assert b"[INFO RSZ-0098] No setup violations found" in log
    assert b"Found 141 endpoints with hold violations." in log
    assert b"Inserted 49 hold buffers." in log
    before,after=window(log),window(log,"after")
    assert after["electrical"]==before["electrical"]
    assert after["cells"]==before["cells"]|{"sg13cmos5l_dlygate4sd3_1":5006}
    assert min(after["max"].values())==1.266200
    assert min(after["min"].values())==.250013
    assert after["pins"]==before["pins"]


def test_higher_target():
    log=archive("3.2")
    assert log.startswith(archive("count"))
    assert digest(log)=="78719bb4ec551afde6652375803c267ad323e3ce999872b6d12ba17edd828ceb"
    assert b"Repairing 55 out of 55" in log
    assert b"Resized 44 instances: 44 up" in log
    assert b"Swapped pins on 12 instances" in log
    assert b"Inserted 18 buffers." in log and b"Inserted 49 hold buffers." in log
    a=window(archive("1.2"),"after")
    c=window(log,"after")
    assert min(c["max"].values())==3.251131 and min(c["min"].values())==.250013
    assert c["electrical"]==a["electrical"]==(1,0,0)
    delta=[round(s-a["pins"][k][0],6) for k,(s,h) in c["pins"].items()]
    assert (min(delta),max(delta))==(.953911,2.051305)
    assert sum(h<a["pins"][k][1] for k,(s,h) in c["pins"].items())==8
    assert sum(h<.30 for h in c["min"].values())==304
    assert sum(h<.30 for h in a["min"].values())==301
    assert sum(c["cells"].values())-sum(a["cells"].values())==18
    counts=Counter(c["cells"])
    counts.subtract(a["cells"])
    assert counts.pop("sg13cmos5l_buf_2")==18
    assert sum(-v for v in counts.values() if v<0)==26
    for k,n in counts.items():
        if n<0:
            assert k.endswith("_1") and counts[k[:-1]+"2"]==-n


def test_area_from_site_counts():
    # Widths in 0.48 µm sites from the hash-checked dev4 standard cell LEF.
    sizes=dict(a21o=(7,8),a21oi=(5,8),inv=(3,4),mux2=(10,11),nand2=(4,6),
               nand2b=(5,8),nor2b=(5,7),nor3=(5,9),nor4=(6,12))
    widths={"sg13cmos5l_"+k+"_"+str(i):v for k,x in sizes.items() for i,v in enumerate(x,1)}
    widths.update(sg13cmos5l_buf_2=5,sg13cmos5l_dlygate4sd3_1=9)
    a,c=(b.sites(archive(name),widths) for name in ("1.2","3.2"))
    assert (a,c)==(441,597)
    assert (c-a)*Decimal("1.8144")==Decimal("283.0464")


def test_wrong_labels_and_truncated_queries():
    raw=archive("count")
    with pytest.raises(AssertionError):
        window(raw.replace(b"Limit min",b"Limit max",1))
    with pytest.raises(AssertionError):
        window(raw[:-10])
    with pytest.raises(AssertionError):
        window(raw+raw)
