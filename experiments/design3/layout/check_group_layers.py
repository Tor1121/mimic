# SPDX-License-Identifier: Apache-2.0
"""The mixed profile reproduces the grouped trial apart from two routing settings."""
import json

import pytest

import dev4
import grt_profile as profiles


def config(tmp_path):
    raw = dict(PL_TARGET_DENSITY_PCT=49, PL_TIMING_DRIVEN=True,
               CLOCK_PERIOD=20.833333, DRT_OPT_ITERS=60, EXTEND_STRIPES_SRAM_ARRAY_EVERY_OTHER=True,
               RUN_IRDROP_REPORT=True, RUN_LVS=True, ERROR_ON_PDN_VIOLATIONS=True,
               ERROR_ON_ILLEGAL_OVERLAPS=False, MACROS={dev4.RAM:dict(lef=["pdk_dir::"+dev4.LEF])},
               meta=dict(flow="Classic", substituting_steps=dev4.STEPS))
    base = tmp_path/"base.json"
    base.write_text(json.dumps(raw))
    for name in ("groups8","groups8-m1"):
        profiles.prepare(base,name,tmp_path/name)
    existing = dev4.load(tmp_path/"groups8")
    trial = dev4.load(tmp_path/"groups8-m1")
    assert trial == existing|dict(RT_MIN_LAYER="Metal1",RT_CLOCK_MIN_LAYER="Metal2")
    dev4.validate(trial,classify=True)
    assert profiles.identify(trial) == "groups8-m1"
    trial.update(GRT_OVERFLOW_ITERS=50, PL_ROUTABILITY_DRIVEN=True, RT_CLOCK_MAX_LAYER=None,
                 RT_MAX_LAYER="Metal4", PDK=dev4.PDK, PDK_ROOT=str(tmp_path), RUN_ANTENNA_REPAIR=True,
                 ERROR_ON_TR_DRC=True, RUN_MAGIC_DRC=True, ERROR_ON_LVS_ERROR=True)
    trial["MACROS"][dev4.RAM]["lef"] = [str(tmp_path/dev4.PDK/dev4.LEF)]
    trial["meta"]["librelane_version"] = dev4.VERSION
    dev4.validate(trial,classify=True,resolved=True)
    assert profiles.identify(trial,resolved=True) == "groups8-m1"
    return trial


@pytest.mark.parametrize("key,value", [
    ("RT_CLOCK_MIN_LAYER","Metal1"), ("RT_CLOCK_MAX_LAYER","Metal3"), ("RT_MAX_LAYER","TopMetal1"),
    ("RT_MIN_LAYER","Metal3"), ("GRT_OVERFLOW_ITERS",5), ("PL_ROUTABILITY_DRIVEN",False),
    ("DRT_OPT_ITERS",59), ("RUN_MAGIC_DRC",False), ("RUN_ANTENNA_REPAIR",False),
    ("ERROR_ON_TR_DRC",False), ("ERROR_ON_LVS_ERROR",False), ("RUN_IRDROP_REPORT",False),
])
def test_reject_changed_profile(tmp_path,key,value):
    d = config(tmp_path)
    with pytest.raises(ValueError):
        dev4.validate(d|{key:value},classify=True,resolved=True)
