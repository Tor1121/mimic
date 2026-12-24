# SPDX-License-Identifier: Apache-2.0
"""The scratch router has a smaller work budget. All checks use the final router."""
import pytest

import dev4
import grt_profile
import probe_window
from check_early_margin import case


def test_prepare_both_copies(tmp_path):
    path, resolved = case(tmp_path)
    raw = dev4.load(path)
    target = tmp_path/"merged"
    grt_profile.prepare(path,grt_profile.PROBE,target)
    grt_profile.prepare(path,grt_profile.EARLY,tmp_path/"early")
    cfg = dev4.load(target)
    assert cfg == dev4.load(tmp_path/"early") | {grt_profile.LIMIT:9}
    assert cfg["DRT_OPT_ITERS"]==60 and dev4.load(path)==raw
    dev4.validate(cfg,classify=True)
    final = resolved | {grt_profile.SETUP:3.2,grt_profile.LIMIT:9}
    dev4.validate(final,resolved=True,classify=True)
    assert grt_profile.identify(final,resolved=True)==grt_profile.PROBE
    for k,v in ((grt_profile.LIMIT,60),(grt_profile.LIMIT,"9"),("DRT_OPT_ITERS",9),
                ("CTS_SINK_CLUSTERING_SIZE",8), ("RUN_IRDROP_REPORT",False),
                ("ERROR_ON_TR_DRC",False), ("RUN_ANTENNA_REPAIR",False),
                ("RT_MIN_LAYER","Metal1"),(grt_profile.SETUP,1.2)):
        with pytest.raises(ValueError):
            dev4.validate(final|{k:v},resolved=True,classify=True)


def test_one_setting_can_differ():
    final = dict(meta={"step":"OpenROAD.DetailedRouting"}, DRT_OPT_ITERS=60,
                 DRT_ANTENNA_REPAIR_ITERS=6,DRT_ANTENNA_REPAIR_MARGIN=15,OPENROAD_THREADS=5)
    probe = dict(final,DRT_OPT_ITERS=9)
    probe_window.compare(probe,final)
    for k,v in (("DRT_OPT_ITERS",2), ("DRT_ANTENNA_REPAIR_ITERS",0),
                ("DRT_ANTENNA_REPAIR_MARGIN",0),("OPENROAD_THREADS",4)):
        with pytest.raises(ValueError):
            probe_window.compare(probe|{k:v},final)
        with pytest.raises(ValueError):
            probe_window.compare(probe,final|{k:v})
    with pytest.raises(ValueError):
        probe_window.compare(probe|{"DRT_ANTENNA_REPAIR_ITERS":3},final|{"DRT_ANTENNA_REPAIR_ITERS":3})


def test_reject_changed_plugin():
    with pytest.raises(ValueError,match="Changed probe source"):
        probe_window.render("class RepairRouting:\n    pass\n")
