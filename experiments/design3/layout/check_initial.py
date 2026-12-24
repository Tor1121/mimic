# SPDX-License-Identifier: Apache-2.0
"""Check the initial solver trials against the unchanged 49% placement input."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

import pytest

from routing import initial,place_read,router_place

HERE=Path(__file__).parent/"routing"


def test_initial_controls():
    saved=json.loads((HERE/"e1-49-initial-banks.json").read_bytes())
    grid=json.loads((HERE/"e1-49-ndr-none-cuts.json").read_bytes())
    control=saved["base"]
    inputs=control["initial"]
    assert inputs["nets"]==31587
    assert len(inputs["pins"])==22
    for threshold,count in (("150",22),("200",6),("257",2)):
        ignored=[k for k,n in inputs["pins"].items() if n>=int(threshold)]
        assert len(ignored)==count and sorted(ignored)==inputs["ignored"][threshold]
    assert {p for p in inputs["ignored"]["200"] if p not in ("clk","rst_ni")}=={
        f"u_core.g_sm[{i}].pc[0]" for i in range(4)}
    for n in (None,150,257):
        if n and str(n) not in saved:
            assert not (HERE/f"e1-49-init{n}.json").exists()
            continue
        stem="e1-49-"+("place-base" if n is None else f"init{n}")
        info=control if n is None else saved[str(n)]
        result=json.loads((HERE/(stem+".json")).read_bytes())
        assert result["placement"]["odb_sha256"]==info["after"]["odb"]
        assert result["previous"]["odb"]==control["before"]["odb"]
        assert result["counts"]==place_read.totals(result["placement"],grid)
        assert [b["machine"] for b in info["banks"]]==list(range(4))
        assert all(b["count"]==512 and 0<=b["x_nm"][0]<b["x_nm"][1]<=1724160 and
                   0<=b["y_nm"][0]<b["y_nm"][1]<=710640 for b in info["banks"])
        log=gzip.decompress((HERE/(stem+".log.gz")).read_bytes())
        assert sha256(log).hexdigest()==result["log_sha256"]
        cmd,=re.findall(rb"^\+ global_placement .*$",log,re.M)
        if n is None:
            baseline=result
            base_command=cmd
        else:
            for k in ("previous","version","requested","pdk","src","grid"):
                assert result[k]==baseline[k]
            assert cmd==base_command+router_place.extra(n)
            assert result["overrides"]=={"placement_argument":router_place.extra(n).decode().strip()}
    assert any(k!="base" for k in saved)


@pytest.mark.parametrize("setting",[False,"150",150.0,200,0])
def test_not_a_measured_change(setting):
    with pytest.raises(ValueError):
        router_place.extra(setting)


def test_grid_requires_the_router():
    cmd="+ global_placement -density 0.49 -timing_driven -routability_driven"
    assert place_read.router_feedback(cmd+router_place.extra().decode())
    for n in (150,257):
        trial=cmd+router_place.extra(n).decode()
        assert not place_read.router_feedback(trial)
        with pytest.raises(ValueError):
            place_read.router_feedback(trial+router_place.extra().decode())
    with pytest.raises(ValueError):
        place_read.router_feedback(cmd)


def test_after_clock_tree():
    grid=json.loads((HERE/"e1-49-ndr-none-cuts.json").read_bytes())
    old=json.loads((HERE/"e1-49-cut-history.json").read_bytes())["positions"]
    new=json.loads((HERE/"e1-49-init257-cuts.json").read_bytes())
    assert list(new)==["detailedplacement","cts","resizertimingpostcts"]
    for a,b,expected in zip((old[k] for k in new),new.values(),
                            [(1455,1312,17862,8175),(1472,1395,21750,11297),(1502,1451,27516,14975)],
                            strict=True):
        assert a["odb_sha256"]!=b["odb_sha256"] and a["top_pins"]==b["top_pins"]==42
        x,y=place_read.totals(a,grid),place_read.totals(b,grid)
        assert (x["peak"],y["peak"],x["excess"],y["excess"])==expected


def test_latch_locations():
    prefix="UNITS DISTANCE MICRONS 1000 ;\n"
    rows=[f"- {initial.latch(i,w,b)} sg13cmos5l_dlhrq_1 + PLACED ( {w} {b} ) N ;"
          for i in range(4) for w in range(32) for b in range(16)]
    data=initial.banks(prefix+"\n".join(rows))
    assert data[3]==dict(machine=3,count=512,x_nm=[0,31],y_nm=[0,15])
    for bad in (rows[:-1],rows+[rows[0]]):
        with pytest.raises(ValueError):
            initial.banks(prefix+"\n".join(bad))
    with pytest.raises(ValueError):
        initial.nets("NETS 1 ;\n    - data ( source X ) ( cell D ) + USE SIGNAL ;\nEND NETS")
