# SPDX-License-Identifier: Apache-2.0
"""Keep the first routed extraction and the repaired one distinct."""
import pytest

from check_clock_compare import build, write
import clock_compare as cc
import clock_local


def metrics(folder):
    sta=build(folder)
    values=cc.load(sta/"state_out.json")["metrics"]
    values["route__wirelength"]=3456789
    # Deliberately misleading aggregate. A reader must use signed corner values.
    values["clock__skew__worst_hold"]=.025
    return values


def test_read_first_route(tmp_path):
    values=metrics(tmp_path)
    values["route__drc_errors"]=17
    file=tmp_path/"trial-metrics.json"
    write(file,values)
    probe=clock_local.probe_metrics(tmp_path)
    full=cc.read(tmp_path)
    assert probe["drc"]==17 and probe["wire_um"]==3456789
    assert probe["probe_sha256"]==cc.digest(file)
    assert probe["corners"]==full["corners"]
    assert probe["limiting"]==full["limiting"]
    assert probe["limiting"]["hold_skew_ns"]["value"]==-1.25
    assert all(not p for p in probe["skew_pins"].values())


@pytest.mark.parametrize("key,bad",[
    ("route__drc_errors",-1),("route__drc_errors",False),
    ("route__wirelength",0),("route__wirelength",None),
    ("timing__setup__ws__corner:"+cc.CORNERS[0],False),
    ("clock__skew__worst_setup__corner:"+cc.CORNERS[-1],"0.2"),
    ("clock__skew__worst_hold__corner:"+cc.CORNERS[0],float("nan")),
    ("timing__hold__ws__corner:unknown",.5),
    ("timing__setup__ws__corner:"+cc.CORNERS[1],None)])
def test_corrupt_trial(tmp_path,key,bad):
    values=metrics(tmp_path)
    if bad is None:
        del values[key]
    else:
        values[key]=bad
    write(tmp_path/"trial-metrics.json",values)
    with pytest.raises((KeyError,ValueError)):
        clock_local.probe_metrics(tmp_path)


def test_same_stage_only(tmp_path):
    a,b=tmp_path/"default",tmp_path/"trial"
    build(a,"original")
    build(b)
    left,right=cc.read(a),cc.read(b)
    with pytest.raises(ValueError, match="Different stages"):
        cc.compare(left,right|dict(probe_sha256="1"*64))
    with pytest.raises(ValueError, match="Different stages"):
        cc.compare(left|dict(probe_sha256="2"*64),right)
    with pytest.raises(ValueError, match="never a finished layout"):
        clock_local.read(tmp_path,"ndr-none",finished=True,probe=True)
