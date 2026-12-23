# SPDX-License-Identifier: Apache-2.0
"""Keep the guarded clock tree while restoring the ordinary signal layers."""
import json
from pathlib import Path
import shutil

import pytest

from check_group_layers import config
import dev4
import grt_profile as profiles
import macro_feedback as feedback
import stopped_views

CASES = Path(__file__).resolve().parent / "feedback_cases"


def standard(tmp_path):
    resolved = config(tmp_path)
    profiles.prepare(tmp_path/"base.json", "groups8-s7", tmp_path/"groups8-s7")
    new = dev4.load(tmp_path/"groups8-s7")
    assert new == dev4.load(tmp_path/"groups8") | {"CTS_SINK_CLUSTERING_SIZE": 7}
    dev4.validate(new, classify=True)
    assert profiles.identify(new) == "groups8-s7"
    final = resolved | dict(CTS_SINK_CLUSTERING_SIZE=7, CTS_SINK_CLUSTERING_ENABLE=True,
                            MAX_FANOUT_CONSTRAINT=10, CTS_SINK_CLUSTERING_MAX_DIAMETER=None,
                            RT_MIN_LAYER="Metal2", RT_CLOCK_MIN_LAYER=None)
    dev4.validate(final, classify=True, resolved=True)
    assert profiles.identify(final, resolved=True) == "groups8-s7"
    return final


@pytest.mark.parametrize("key,wrong", [
    ("RT_MIN_LAYER","Metal1"), ("RT_CLOCK_MIN_LAYER","Metal1"), ("RT_MAX_LAYER","Metal3"),
    ("MAX_FANOUT_CONSTRAINT",11), ("CTS_SINK_CLUSTERING_SIZE",9),
    ("CTS_SINK_CLUSTERING_ENABLE",False), ("CTS_SINK_CLUSTERING_MAX_DIAMETER",20),
    ("DRT_OPT_ITERS",4), ("RUN_MAGIC_DRC",False), ("ERROR_ON_TR_DRC",False),
    ("RUN_LVS",False), ("RUN_ANTENNA_REPAIR",False), ("ERROR_ON_LVS_ERROR",False),
    ("ERROR_ON_PDN_VIOLATIONS",False), ("RUN_IRDROP_REPORT",False),
])
def test_ordinary_layers(tmp_path,key,wrong):
    new = standard(tmp_path)
    with pytest.raises(ValueError):
        dev4.validate(new | {key:wrong}, classify=True, resolved=True)


def stopped(work):
    run = work/"chip/runs/wokwi"
    sta = run/"60-openroad-stapostpnr"
    rcx = run/"59-openroad-rcx"
    ex = run/"69-magic-spiceextraction"
    checks = work/"chip/verif/layout"
    evidence = work/"evidence"
    for subdir in (sta,rcx,ex,checks,evidence):
        subdir.mkdir(parents=True)
    for fn in ("macro_supply.py",feedback.MAP):
        shutil.copyfile(feedback.ORIGINAL/fn,checks/fn)
    state = {}
    for key,suffix in (("def","def"),("nl","nl.v"),("odb","odb"),("sdc","sdc")):
        path = run/("chip."+suffix)
        path.write_bytes((CASES/"geometry.def").read_bytes() if key=="def" else key.encode())
        state[key] = str(path)
    sums = {k:dev4.digest(Path(v)) for k,v in state.items()}
    (evidence/"timed-hashes.json").write_text(json.dumps(sums))
    (rcx/"chip.nom.spef").write_bytes(b"nominal")
    state["spef"] = {"nom_*":str(rcx/"chip.nom.spef")}
    for f in (rcx/"state_out.json", sta/"state_in.json", sta/"state_out.json", ex/"state_in.json"):
        f.write_text(json.dumps(state))
    (ex/"state_out.json").write_text(json.dumps({"metrics":{feedback.METRIC:12}}))
    (ex/"cif_scale.txt").write_text("0.005\n")
    shutil.copyfile(CASES/"c2-dev4-feedback.txt",ex/"feedback.txt")
    return run,sta,rcx,ex


def test_failed_route_archive(tmp_path):
    run,sta,rcx,ex = stopped(tmp_path)
    result = stopped_views.keep(tmp_path)
    saved = tmp_path/"stopped"
    assert result == dev4.load(saved/"diagnostic.json")
    assert result["scope"] == "Failed job, diagnostic only"
    assert result["sta"] == dev4.digest(sta/"state_out.json")
    assert result["overlaps"]["entries"] == 12
    feedback.bind(result["overlaps"],12,result["sha256"]["def"],dev4.digest(ex/"feedback.txt"))
    assert result["sha256"]["spef"] == dev4.digest(rcx/"chip.nom.spef")
    assert not (run/"final").exists()
    with pytest.raises(ValueError,match="replace"):
        stopped_views.keep(tmp_path)


@pytest.mark.parametrize("case,detail", [
    ("odb","Different timing hash"), ("sta","Changed timing input"), ("rcx","follow extraction"),
    ("scale","different DEF or scale"), ("def","different DEF or scale"),
    ("marker","macro_supply.py overlaps failed"), ("count","Overlap entry count differs from Magic"),
    ("extraneous","Unexpected view"), ("corner","nominal parasitics"),
])
def test_failed_route_rejects(tmp_path,case,detail):
    run,sta,rcx,ex = stopped(tmp_path)
    if case=="odb":
        (run/"chip.odb").write_bytes(b"changed")
    elif case in ("sta","rcx","def"):
        f = {"sta":sta/"state_out.json","rcx":rcx/"state_out.json","def":ex/"state_in.json"}[case]
        f.write_text(json.dumps(dev4.load(f)|{"def":"other.def"}))
    elif case=="scale":
        (ex/"cif_scale.txt").write_text("0.05")
    elif case=="marker":
        f = ex/"feedback.txt"
        f.write_text(f.read_text().replace("obsm4","obsm3",1))
    elif case=="count":
        (ex/"state_out.json").write_text(json.dumps({"metrics":{feedback.METRIC:11}}))
    else:
        foreign = tmp_path/"foreign.spef"
        foreign.write_bytes(b"external")
        for f in (rcx/"state_out.json", sta/"state_in.json", sta/"state_out.json"):
            spef = {"nom_*" if case=="extraneous" else "other":str(foreign)}
            f.write_text(json.dumps(dev4.load(f)|{"spef":spef}))
    with pytest.raises(ValueError,match=detail):
        stopped_views.keep(tmp_path)
    assert not (tmp_path/"stopped/diagnostic.json").exists()
