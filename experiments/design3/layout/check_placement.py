# SPDX-License-Identifier: Apache-2.0
"""Pre-CTS placement, clock command and state continuity on synthetic data."""
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from check_clock_compare import build, write
from grt_read import clock_rule, state
from placement import CORNERS, VIEWS, load, save, verify


def sample(work, profile="ndr-none"):
    e = work/"evidence"
    build(e,profile)
    run = work/"chip/runs/wokwi"
    name = "36-openroad-detailedplacement"
    cfg = e/"resolved.json"
    write(cfg,load(cfg)|dict(DESIGN_NAME="chip"))
    views = {key:str(run/name/("chip"+ext)) for key,ext in VIEWS.items()}
    sdfs = {c:str(run/"12-openroad-staprepnr"/c/("chip__"+c+".sdf")) for c in CORNERS}
    for path in [*views.values(),*sdfs.values()]:
        write(Path(path),"test "+path)
    inputs = views|dict(sdf=sdfs,metrics=dict(gates=12))
    path = e/"37-openroad-cts/state_in.json"
    write(e/name/"state_out.json",inputs)
    write(path,inputs)
    write(e/"router-inputs.json",dict(cts=state(path)))
    return e,path


@pytest.mark.parametrize("profile",["original","iters5","iters10","ndr-none"])
def test_readback_without_runner(tmp_path,profile):
    saved = tmp_path/"placed"
    with TemporaryDirectory(dir=tmp_path) as d:
        work=Path(d)
        e,path=sample(work,profile)
        record=save(work,saved)
        assert len(record["views"])==10
        e.rename(tmp_path/"unpacked")
    assert not path.exists()
    assert verify(tmp_path/"unpacked",saved)==record


@pytest.mark.parametrize("key",[*VIEWS,*CORNERS])
def test_no_swapped_input(tmp_path,key):
    e,path = sample(tmp_path)
    saved = tmp_path/"placed"
    save(tmp_path,saved)
    d = load(path)
    original = d["sdf"][key] if key in CORNERS else d[key]
    (saved/Path(original).name).write_text("other placement")
    with pytest.raises(ValueError):
        verify(e,saved)


@pytest.mark.parametrize("bad",["escape","sdf","metrics","clock","symlink","kit","hash","source"])
def test_reject(tmp_path,bad):
    e,path = sample(tmp_path)
    d = load(path)
    if bad=="escape":
        d["nl"] = str(tmp_path/"chip.nl.v")
    elif bad=="sdf":
        del d["sdf"][CORNERS[0]]
    elif bad=="metrics":
        write(path,d|dict(metrics=dict(gates=9)))
    elif bad=="clock":
        p=e/"resolved.json"
        write(p,load(p)|dict(CTS_APPLY_NDR="half"))
    elif bad=="symlink":
        p = Path(d["pnl"])
        p.rename(tmp_path/p.name)
        p.symlink_to(tmp_path/p.name)
    elif bad=="kit":
        write(e/"toolchain.json",{})
    elif bad=="hash":
        Path(d["sdc"]).write_text("different constraints")
    elif bad=="source":
        write(e/"variant.txt","c2")
    if bad in ("escape","sdf"):
        write(path,d)
        write(e/"36-openroad-detailedplacement/state_out.json",d)
    with pytest.raises(ValueError):
        save(tmp_path,tmp_path/"placed")


@pytest.mark.parametrize("selection",["half","none"])
def test_clock_command(tmp_path,selection):
    write(tmp_path/"config.json",dict(CTS_APPLY_NDR=selection))
    p=tmp_path/"openroad-cts.log"
    command="+ clock_tree_synthesis -sink_clustering_enable -apply_ndr "+selection+"\n"
    write(p,command)
    clock_rule(tmp_path,selection)
    for other in ("",command*2,command.replace(selection,"other")):
        write(p,other)
        with pytest.raises(ValueError):
            clock_rule(tmp_path,selection)
