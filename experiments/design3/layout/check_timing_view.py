# SPDX-License-Identifier: Apache-2.0
"""Exercise archive joins with tiny fixtures. None of these files is a timing result."""
import gzip
import json
from pathlib import Path
import pytest

from reproduce_sta import CORNERS, check, inputs, original, sha, load
from timed_receipt import TAG, STIMULUS, receipt, pair


def write(path,x):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(x,sort_keys=True)+"\n" if not isinstance(x,str) else x)
    return path


def fixture(top):
    views={}
    archive={}
    prior=top/"chip/runs/wokwi"
    repeat=top/"chip/runs/repeat"
    src=prior/"89-openroad-stapostpnr"
    def stage(relname):
        file=write(prior/relname,relname)
        archive[relname]=sha(file)
        return file
    for key in ("nl","sdc","def","odb","pnl","vh","json_h"):
        views[key]=sha(stage(f"final/{key}/chip.{key}"))
    sp=stage("final/spef/nom/chip.nom.spef")
    write(src/"state_in.json",{"spef":{"nom_*":"/old/"+sp.name}})
    corners={}
    metrics={}
    sdf={}
    saved={}
    for i,c in enumerate(CORNERS):
        delay=stage(f"final/sdf/{c}/delay.sdf")
        copy=write(repeat/"final"/"sdf"/c/delay.name,delay.read_text())
        sdf[c]=str(copy)
        saved[c]="/old/"+c+"/"+delay.name
        corners[c]={"setup_ns":1+i,"hold_ns":1-i*.2}
        for a in ("setup","hold"):
            metrics[f"timing__{a}__ws__corner:{c}"]=corners[c][a+"_ns"]
            for t in ("","_r2r"):
                metrics[f"timing__{a}{t}_vio__count__corner:{c}"]=0
    old=write(src/"state_out.json",dict(metrics=metrics,sdf=saved))
    corners["sta_sha256"]=sha(old)
    write(top/"evidence/verified.json",dict(clock_ns=20.833333,source="src",variant="d2",
                                          initial=50,verified_sha256=views,corners=corners))
    write(top/"reports/final-hashes.json",archive)
    args=(top,top/"reports",prior/"final/spef")
    dest=top/"chip/write"
    inputs(*args,dest)
    raw=load(dest/"state.json")
    raw.update(sdf=sdf,metrics=metrics)
    write(repeat/"step-openroad-stapostpnr/state_out.json",raw)
    return args,dest,repeat


def test_match(tmp_path):
    args,dest,repeat=fixture(tmp_path)
    assert load(dest/"state.json")["metrics"]=={}
    direct=original(*args,args[2].parent/"sdf")
    assert direct==check(args[0],args[1],dest,repeat)
    write(repeat/"final/sdf"/CORNERS[0]/"delay.sdf","regenerated")
    assert not check(args[0],args[1],dest,repeat)["corners"][CORNERS[0]]["same_file"]
    with pytest.raises(ValueError,match="different delay file"):
        original(*args,repeat/"final/sdf")


@pytest.mark.parametrize("name",["source","spef","old","state","sdc","slack","fail","views","direct"])
def test_different(tmp_path,name):
    args,dest,repeat=fixture(tmp_path)
    file=repeat/"step-openroad-stapostpnr/state_out.json"
    data=load(file)
    before=tmp_path/"chip/runs/wokwi"
    if name=="source":
        write(before/"final/nl/chip.nl","changed")
    if name=="spef":
        write(dest/"chip.nom.spef","changed")
    if name=="old":
        write(before/"89-openroad-stapostpnr/state_out.json",data)
    if name=="state":
        write(dest/"state.json",data)
    if name=="sdc":
        data["sdc"]="other.sdc"
    if name=="slack":
        data["metrics"]["timing__setup__ws__corner:"+CORNERS[1]]-=.001
    if name=="fail":
        data["metrics"]["timing__hold_r2r_vio__count__corner:"+CORNERS[2]]=1
    if name=="views":
        data["sdf"][CORNERS[0]]=data["sdf"][CORNERS[2]]
    if name=="direct":
        write(before/"final/sdf"/CORNERS[0]/"delay.sdf","other")
        with pytest.raises(ValueError):
            original(*args,before/"final/sdf")
        return
    write(file,data)
    with pytest.raises(ValueError):
        check(args[0],args[1],dest,repeat)


def audit(root,corner):
    args,dest,repeat=fixture(root)
    view=check(args[0],args[1],dest,repeat)
    label=CORNERS[0 if corner=="slow" else 2]
    write(root/"verified.json",load(root/"evidence/verified.json"))
    write(root/"timing.json",view)
    observed=dict(variant="d2",corner=corner,nl_sha256=view["views"]["nl"],
                  sdf_sha256=view["corners"][label]["sdf"],reference=TAG,commands_sha256=STIMULUS,
                  log_sha256=sha(write(root/"run.log","run")),
                  paths_sha256=sha(write(root/"paths.txt","paths")),models={"t":"model"},
                  state=5726,latches=2963,clock_gates=40,replies=104,commands=243,
                  samples=8920,rises=99822,control_ps=[2079802065,2079802265],
                  reset=dict(armed_pins="00000000 00000000 00000000",state_ps=20,reset_ps=25,pins_ps=11),
                  timing=dict(corner=corner,paths_checked=6001,extra_paths=1,wire_delays=8,zero_wire_delays=1,
                              ignored_conditions=345,ignored_check_blocks=5766),
                  macro=dict(warnings=6111,test_clock_tied_low=True,test_enable_tied_low=True,
                             memory_output_bits=16))
    for record in ("sim.log","audit.log","result.json"):
        write(root/record,observed)
    write(root/"vvp.exit","0\n")
    return observed


def test_corners(tmp_path):
    slow,fast=tmp_path/"slow",tmp_path/"fast"
    a,b=audit(slow,"slow"),audit(fast,"fast")
    assert pair(slow,fast)["slow"]["sdf_sha256"]==a["sdf_sha256"]
    with pytest.raises(ValueError):
        pair(slow,slow)
    for record in ("sim.log","audit.log","result.json"):
        write(slow/record,dict(a,models=b["models"]|{"u":"new"}))
    with pytest.raises(ValueError,match="Mismatched"):
        pair(slow,fast)


@pytest.mark.parametrize("same_file", [False, True])
@pytest.mark.parametrize("corner", ["slow", "fast"])
def test_regenerated(tmp_path, same_file, corner):
    observed=audit(tmp_path,corner)
    f=tmp_path/"timing.json"
    view=load(f)
    label=CORNERS[0 if corner=="slow" else 2]
    if not same_file:
        view["corners"][label].update(original="0"*64,same_file=False)
        write(f,view)
    write(tmp_path/"repeat.log","Reran timing")
    with pytest.raises(ValueError,match="Missing regenerated"):
        receipt(tmp_path,corner)
    path=tmp_path/"corner.sdf.gz"
    path.write_bytes(gzip.compress(b"another annotation"))
    with pytest.raises(ValueError,match="Different regenerated"):
        receipt(tmp_path,corner)
    data=(tmp_path/"chip/runs/repeat/final/sdf"/label/"delay.sdf").read_bytes()
    path.write_bytes(gzip.compress(data))
    assert receipt(tmp_path,corner)["sdf_sha256"]==observed["sdf_sha256"]


@pytest.mark.parametrize("field,value",[
 ("corner","fast"),("variant","c2"),("nl_sha256","none"),("commands_sha256","anything"),
 ("state",5724),("clock_gates",41),("sdf_sha256","other"),("control_ps",[1,2]),
 ("replies",103),("rises",99821),("samples",8919),("reference","other"),
 ("paths_sha256","wrong"),("log_sha256","wrong"),
 ("macro",dict(warnings=6111,test_clock_tied_low=True,test_enable_tied_low=True,memory_output_bits=15)),
 ("reset",dict(armed_pins="00000000 00000000 00000000",state_ps=110417,reset_ps=15,pins_ps=12)),
])
def test_wrong_evidence(tmp_path,field,value):
    data=audit(tmp_path,"slow")
    data[field]=value
    for record in ("sim.log","audit.log","result.json"):
        write(tmp_path/record,data)
    with pytest.raises(ValueError):
        receipt(tmp_path,"slow")

@pytest.mark.parametrize("update",[
    {"corner":"fast"},
    {"ignored_conditions":0,"ignored_check_blocks":6111},
    {"ignored_conditions":346,"ignored_check_blocks":5765},
    {"ignored_conditions":6111,"ignored_check_blocks":0},
])
def test_wrong_annotation(tmp_path,update):
    data=audit(tmp_path,"slow")
    data["timing"].update(update)
    for record in ("sim.log","audit.log","result.json"):
        write(tmp_path/record,data)
    with pytest.raises(ValueError,match="Timing audit mismatch"):
        receipt(tmp_path,"slow")
