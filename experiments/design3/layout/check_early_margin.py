# SPDX-License-Identifier: Apache-2.0
"""Raise only the setup target for the seven-sink Metal2 to Metal4 trial."""
import json

import pytest

from check_standard_route import standard
import dev4
import grt_profile as profiles


BASE = dict(RUN_POST_GRT_RESIZER_TIMING=True, GRT_RESIZER_HOLD_SLACK_MARGIN=0.25,
            GRT_RESIZER_SETUP_SLACK_MARGIN=1.2)
KEY = "GRT_RESIZER_SETUP_SLACK_MARGIN"


def case(tmp_path):
    final = standard(tmp_path) | BASE
    original = dev4.load(tmp_path/"base.json") | BASE
    path = tmp_path/"original.json"
    path.write_text(json.dumps(original))
    return path, final


def test_only_setup(tmp_path):
    path, final = case(tmp_path)
    original = path.read_bytes()
    profiles.prepare(path,"groups8-s7",tmp_path/"baseline")
    profiles.prepare(path,"groups8-s7-t32",tmp_path/"config_merged.json")
    new = dev4.load(tmp_path/"config_merged.json")
    assert path.read_bytes() == original
    assert new == dev4.load(tmp_path/"baseline") | {KEY:3.2}
    dev4.validate(new,classify=True)
    (tmp_path/"stage.txt").touch()
    assert profiles.from_reports(tmp_path) == "groups8-s7-t32"
    assert profiles.identify(final,resolved=True) == "groups8-s7"
    updated = final | {KEY:3.2}
    dev4.validate(updated,resolved=True,classify=True)
    assert profiles.identify(updated,resolved=True) == "groups8-s7-t32"
    for k,value in [(KEY,3.19), (KEY,"3.2"), ("RT_MIN_LAYER","Metal1"),
                    ("CTS_SINK_CLUSTERING_SIZE",8), ("PL_SKIP_INITIAL_PLACEMENT",False),
                    ("GRT_RESIZER_ALLOW_SETUP_VIOS",True), ("GRT_RESIZER_FIX_HOLD_FIRST",True),
                    ("GRT_RESIZER_HOLD_SLACK_MARGIN",0.20), ("RUN_POST_GRT_RESIZER_TIMING",False),
                    ("RUN_IRDROP_REPORT",False), ("DRT_OPT_ITERS",4), ("RUN_ANTENNA_REPAIR",False)]:
        with pytest.raises(ValueError):
            dev4.validate(updated | {k:value},resolved=True,classify=True)


@pytest.mark.parametrize("k",list(BASE))
def test_missing_inputs(tmp_path,k):
    path,_ = case(tmp_path)
    cfg = dev4.load(path)
    del cfg[k]
    path.write_text(json.dumps(cfg))
    with pytest.raises(ValueError):
        profiles.prepare(path,"groups8-s7-t32",tmp_path/"unexpected")
    assert not (tmp_path/"unexpected").exists()
