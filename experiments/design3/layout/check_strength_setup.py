# SPDX-License-Identifier: Apache-2.0
"""Use dev4's actual library messages and keep the reference-slack assertion."""
from pathlib import Path
import json
import shutil
import subprocess

import pytest

import dev4
import strength_setup as sta
from check_guide_api import prepare


def stage(tmp_path):
    chip,meta=prepare(tmp_path)
    target=chip/dev4.STRENGTH
    shutil.copyfile(dev4.HERE.parents[2]/dev4.STRENGTH,target)
    patch=dev4.HERE.parents[1]/"design2/timing/margin.patch"
    subprocess.run(["git","apply","--include="+dev4.STRENGTH,str(patch)],cwd=chip,check=True)
    dev4.adapt_guides(chip,meta)
    return chip,meta


def test_scope_is_only_the_reader(tmp_path):
    chip,meta=stage(tmp_path)
    old=dev4.fingerprint(chip)
    before=(chip/dev4.STRENGTH).read_bytes()
    assert dev4.digest(chip/dev4.STRENGTH)==dev4.STRENGTH_SOURCE
    dev4.adapt_strength(chip,meta)
    assert old==dev4.load(meta/"flow-inputs-before-strength.json")
    new=old|{dev4.STRENGTH:dev4.STRENGTH_DEV4,dev4.SETUP:dev4.digest(dev4.HERE/"strength_setup.py")}
    assert new==dev4.load(meta/"flow-inputs.json")==dev4.fingerprint(chip)
    after=(chip/dev4.STRENGTH).read_bytes()
    assert before.split(b"    setup = ")[0]==after.split(b'    log = report(slow / "sta.log")')[0]+b'    log = report(slow / "sta.log")\n'
    assert before.split(b"proc slack {}")[1]==after.split(b"proc slack {}")[1]
    assert b"> .0002:" in after and b"balance_paths [follow_paths" in after
    compile(after,dev4.STRENGTH,"exec")
    with pytest.raises(ValueError):
        dev4.adapt_strength(chip,meta)
    for key in (dev4.STRENGTH,dev4.SETUP):
        path=chip/key
        data=path.read_bytes()
        path.write_bytes(data+b"\n")
        with pytest.raises(ValueError):
            dev4.fingerprint(chip)
        path.write_bytes(data)


@pytest.mark.parametrize("fault",["input","prior","already"])
def test_different_flow_is_rejected(tmp_path,fault):
    chip,meta=stage(tmp_path)
    if fault=="input":
        (chip/dev4.STRENGTH).write_bytes(b"")
    if fault=="prior":
        (meta/"flow-inputs.json").write_text("{}")
    if fault=="already":
        (chip/dev4.SETUP).touch()
    with pytest.raises(ValueError):
        dev4.adapt_strength(chip,meta)


def example(root,monkeypatch):
    slow=root/sta.SLOW
    slow.mkdir()
    cfg=dict(sta.SETTINGS,**dict.fromkeys(sta.ABSENT),meta={"librelane_version":"3.1.0.dev4"},
             PDK="ihp-sg13cmos5l",PDK_ROOT=str(root),DESIGN_NAME="chip",
             FALLBACK_SDC=str(root/"base.sdc"),EXTRA_LIBS=None,SIGNOFF_SDC_FILE=None,PNR_SDC_FILE=None)
    nl=root/"chip.nl.v"
    spef=root/"chip.nom.spef"
    nl.write_text("example")
    spef.write_text("nominal")
    (root/"config.json").write_text(json.dumps(cfg))
    (root/"state_in.json").write_text(json.dumps({"nl":str(nl),"spef":{"nom_*":str(spef)}}))
    libs=[root/cfg["PDK"]/"libs.ref"/name for name,_ in sta.LIBS]
    hashes={p:sha for p,(_,sha) in zip(libs,sta.LIBS)}
    hashes[root/"base.sdc"]=sta.SDC
    original=sta.digest
    monkeypatch.setattr(sta,"digest",lambda p:hashes[p] if p in hashes else original(p))
    log=[f"+ define_corners {sta.SLOW}"]
    log.extend(f"Reading cell library for the '{sta.SLOW}' corner at '{p}'…" for p in libs)
    log.extend([f"Reading top-level netlist at '{nl}'…","Linking design 'chip' from netlist…",
                f"Reading design constraints file at '{root}/base.sdc'…",
                f"Reading top-level design parasitics for the '{sta.SLOW}' corner at '{spef}'…"])
    return log,slow,nl,spef,hashes


def test_replay_command_order(tmp_path,monkeypatch):
    log,slow,nl,spef,_=example(tmp_path,monkeypatch)
    cmd=sta.setup("\n".join(log),slow,nl,spef).splitlines()
    assert cmd[:2]==[sta.UNITS,"define_corners "+sta.SLOW]
    assert len([s for s in cmd if s.startswith("read_liberty ")])==3
    assert cmd[5:7]==["read_verilog "+sta.quote(nl),"link_design {chip}"]
    assert "set ::env(CLOCK_PERIOD) {20.833333}" in cmd
    assert cmd[-3:]==["set ::env(OPENLANE_SDC_IDEAL_CLOCKS) 0",
                      "read_sdc "+sta.quote(tmp_path/"base.sdc"),f"read_spef -corner {sta.SLOW} {sta.quote(spef)}"]


@pytest.mark.parametrize("fault",["duplicate","missing","legacy","other","signoff","clock","library",
                                  "constraints","unexpected","nl","spef","order"])
def test_mismatched_input(tmp_path,monkeypatch,fault):
    log,slow,nl,spef,hashes=example(tmp_path,monkeypatch)
    if fault=="duplicate":
        log.insert(2,log[2])
    elif fault=="missing":
        log.pop(3)
    elif fault=="legacy":
        log.insert(0,"+ set_cmd_units -time ns")
    elif fault=="other":
        log[1]=log[1].replace("nom_slow","nom_typ")
    elif fault in ("signoff","clock"):
        path=tmp_path/"config.json"
        cfg=json.loads(path.read_bytes())
        cfg["CLOCK_PERIOD" if fault=="clock" else "SIGNOFF_SDC_FILE"]=21
        path.write_text(json.dumps(cfg))
    elif fault=="library":
        hashes[next(iter(hashes))]="wrong"
    elif fault=="constraints":
        hashes[tmp_path/"base.sdc"]="wrong"
    elif fault=="unexpected":
        log.append("Reading extra timing library for the slow corner")
    elif fault=="order":
        log[1],log[2]=log[2],log[1]
    elif fault=="nl":
        nl=tmp_path/"different"/nl.name
        nl.parent.mkdir()
        nl.write_text("changed")
    elif fault=="spef":
        spef=tmp_path/"another.spef"
        spef.write_text("changed")
    with pytest.raises(ValueError):
        sta.setup("\n".join(log),slow,nl,spef)


@pytest.mark.parametrize("bad",["x{","line\nbreak","a\\b","a\r","x}","ab\x00"])
def test_reject_tcl_metacharacters(bad):
    with pytest.raises(ValueError):
        sta.quote(Path(bad))
