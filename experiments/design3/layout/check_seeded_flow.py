# SPDX-License-Identifier: Apache-2.0
"""Require the native checks and an intact extra step for the grouped layout."""
import json
from pathlib import Path

import pytest

import dev4
import grt_profile
import power
from routing import hints

def encode(p,d):
    p.write_text(json.dumps(d))
    return p


def raw():
    return dict(PL_TARGET_DENSITY_PCT=49,CLOCK_PERIOD=20.833333,DRT_OPT_ITERS=60,PL_TIMING_DRIVEN=True,
                RUN_IRDROP_REPORT=True,RUN_LVS=True,EXTEND_STRIPES_SRAM_ARRAY_EVERY_OTHER=True,
                ERROR_ON_PDN_VIOLATIONS=True,ERROR_ON_ILLEGAL_OVERLAPS=False,
                MACROS={dev4.RAM:dict(lef=["pdk_dir::"+dev4.LEF])},
                meta=dict(flow="Classic",substituting_steps=dev4.STEPS))


def grouped(tmp_path):
    cfg=encode(tmp_path/"merged.json",raw())
    grt_profile.prepare(cfg,"groups8")
    return dev4.load(cfg)


def test_extra_step(tmp_path):
    doc=grouped(tmp_path)
    dev4.validate(doc,classify=True)
    assert doc==raw()|dict(PL_SKIP_INITIAL_PLACEMENT=True,DRT_SAVE_DRC_REPORT_ITERS=5,
                 CTS_APPLY_NDR="none",meta=dict(flow="Classic",substituting_steps={
                     **dev4.STEPS,"+Odb.ApplyDEFTemplate":"Mimic.SeedGroups"}))
    assert grt_profile.identify(doc)=="groups8"
    resolved=dict(doc,GRT_OVERFLOW_ITERS=50,RT_MIN_LAYER="Metal2",RT_CLOCK_MIN_LAYER=None)
    assert grt_profile.identify(resolved,resolved=True)=="groups8"
    for k in grt_profile.GROUPS:
        copy=dict(doc)
        del copy[k]
        with pytest.raises(ValueError):
            grt_profile.identify(copy)


@pytest.mark.parametrize("k,v",[
    ("RUN_IRDROP_REPORT",False),("RUN_LVS",False),("ERROR_ON_PDN_VIOLATIONS",False),
    ("DRT_OPT_ITERS",59),("PL_SKIP_INITIAL_PLACEMENT",False),("PL_TIMING_DRIVEN",False),
    ("CTS_APPLY_NDR","half"),("DRT_SAVE_DRC_REPORT_ITERS",0),("PL_SKIP_INITIAL_PLACEMENT",1)])
def test_missing_option(tmp_path,k,v):
    with pytest.raises(ValueError):
        dev4.validate(grouped(tmp_path)|{k:v},classify=True)


def test_missing_step(tmp_path):
    for name in (*dev4.STEPS,*grt_profile.SEED):
        cfg=grouped(tmp_path)
        del cfg["meta"]["substituting_steps"][name]
        with pytest.raises(ValueError):
            dev4.validate(cfg,classify=True)


def test_install_once(tmp_path):
    chip=tmp_path/"chip"
    meta=tmp_path/"evidence"
    (chip/"src").mkdir(parents=True)
    meta.mkdir()
    (meta/"variant.txt").write_text("e1\n")
    encode(chip/"src/config_merged.json",grouped(tmp_path))
    def copy(key,f):
        target=chip/key
        target.parent.mkdir(exist_ok=True,parents=True)
        target.write_bytes(f.read_bytes())
    for f,v in dev4.FILES.items():
        copy(f,dev4.HERE/v)
    original=dev4.HERE.parents[2]
    for k in (*dev4.UNCHANGED,"src/config.json","librelane_plugin_route.py","src/librelane_plugin_mimic_repair.py"):
        copy(k,original/k)
    before=dev4.fingerprint(chip)
    encode(meta/"flow-inputs.json",before)
    dev4.add_groups(chip,meta)
    assert dev4.load(meta/"flow-inputs-before-groups.json")==before
    assert dev4.load(meta/"flow-inputs.json")==dev4.fingerprint(chip)
    assert before.keys()|dev4.GROUP_FILES.keys()==dev4.fingerprint(chip).keys()
    with pytest.raises(ValueError):
        dev4.add_groups(chip,meta)
    (chip/"mimic_hint/seed.tcl").write_text("")
    with pytest.raises(ValueError):
        dev4.fingerprint(chip)


def test_position_evidence(tmp_path):
    receipt=dev4.load(dev4.HERE/"routing/e1-49-seeds.json")
    seed=dev4.load(dev4.HERE/"routing/e1-49-bands.json")
    assert receipt["cells"]==31552 and receipt["seed"]==seed["seed"]
    assert receipt["before"]==seed["input_def"]!=receipt["after"]
    before,group,after=[tmp_path/n for n in ("29-odb-applydeftemplate","30-mimic-seedgroups","31-openroad-globalplacement")]
    for f in (before,group,after):
        f.mkdir()
    initial=dict(nl="n",sdc="s",pnl="p",def_file="before",metrics={dev4.GRID:0})
    final=initial|dict(def_file="after")
    for d in (before/"state_out.json",group/"state_in.json"):
        encode(d,initial)
    for d in (group/"state_out.json",after/"state_in.json"):
        encode(d,final)
    positions=encode(group/"positions.json",receipt)
    (group/"mimic-seedgroups.log").write_text("Mimic placed 31552 movable seeds with one fixed SRAM")
    log=after/"openroad-globalplacement.log"
    good="+ global_placement -density 0.49 -timing_driven -routability_driven -skip_initial_place\nOdb location = 31552"
    log.write_text(good)
    assert power.group_placement(tmp_path)["seed_positions"]==dev4.digest(positions)
    for wrong in ("timing_driven","routability_driven","skip_initial_place","31552"):
        log.write_text(good.replace(wrong,"x"))
        with pytest.raises(ValueError):
            power.group_placement(tmp_path)
    log.write_text(good)
    encode(positions,receipt|dict(cells=31551))
    with pytest.raises(ValueError):
        power.group_placement(tmp_path)


def test_missing_cells(tmp_path):
    before=tmp_path/"before"
    after=tmp_path/"after"
    before.write_text("DEF\nCOMPONENTS 1 ;\n    - c m ;\nEND COMPONENTS\n")
    after.write_text(before.read_text().replace("c m ;","c m + PLACED ( 5 5 ) N ;"))
    with pytest.raises(ValueError,match="preserve"):
        hints.verify(before,after,"c 5 5\n")
