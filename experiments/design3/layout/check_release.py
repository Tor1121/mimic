# SPDX-License-Identifier: Apache-2.0
"""Keep the one release pilot identifiable and both route counts visible."""
import pytest

from rc1 import inputs, record


def configuration():
    cfg = dict(inputs.FIXED)
    cfg.update(meta=dict(flow="Classic",substituting_steps=inputs.STEPS.copy(),
                         librelane_version=inputs.RELEASE),
               PDK="ihp-sg13cmos5l",PDK_ROOT="/kit/"+inputs.KIT,
               PL_TARGET_DENSITY_PCT=49,CTS_APPLY_NDR="half",CTS_SINK_CLUSTERING_SIZE=None,
               RT_MIN_LAYER="Metal2",RT_MAX_LAYER="Metal4",DRT_SEED=-1,GRT_OVERFLOW_ITERS=50)
    for k in ("RUN_LVS","RUN_IRDROP_REPORT","RUN_MAGIC_DRC","RUN_ANTENNA_REPAIR",
              "RUN_DRT","RUN_SPEF_EXTRACTION","RUN_MCSTA","RUN_MAGIC_STREAMOUT",
              "ERROR_ON_LVS_ERROR","ERROR_ON_PDN_VIOLATIONS","ERROR_ON_TR_DRC","ERROR_ON_ILLEGAL_OVERLAPS"):
        cfg[k] = True
    return cfg


def test_keep_the_images_separate():
    cfg = configuration()
    inputs.check(cfg,True,inputs.RELEASE)
    with pytest.raises(ValueError):
        inputs.check(cfg,True)
    cfg["meta"]["librelane_version"] = inputs.VERSION
    inputs.check(cfg,True)
    with pytest.raises(ValueError):
        inputs.check(cfg,True,inputs.RELEASE)
    with pytest.raises(ValueError):
        record.label("3.1.0.dev4")


@pytest.mark.parametrize("key,value", [
    ("DRT_OPT_ITERS",59),("DRT_SEED",42),("DRT_ANTENNA_REPAIR_ITERS",0),
    ("RUN_DRT",False),("RUN_ANTENNA_REPAIR",False),("RUN_SPEF_EXTRACTION",False),
    ("RUN_MCSTA",False),("RUN_IRDROP_REPORT",False),("ERROR_ON_ILLEGAL_OVERLAPS",False),
    ("ERROR_ON_TR_DRC",False),("ERROR_ON_LVS_ERROR",False),("ERROR_ON_PDN_VIOLATIONS",False),
    ("CTS_SINK_CLUSTERING_SIZE",7),("CTS_APPLY_NDR","none"),("RT_MIN_LAYER","Metal1"),
    ("RT_MAX_LAYER","TopMetal1"),("GRT_OVERFLOW_ITERS",5),("PDK_ROOT","/kit/other")])
def test_reject_changed_settings(key,value):
    with pytest.raises(ValueError):
        inputs.check(configuration()|{key:value},True,inputs.RELEASE)


def test_keep_antenna_pass_separate(tmp_path):
    for name,count in (("47-project-repairrouting/probe-01-openroad-detailedrouting",3),
                       ("48-openroad-detailedrouting",2),("49-openroad-repairantennaspostdrt",0)):
        p = tmp_path/name
        p.mkdir(parents=True)
        record.write(p/"state_out.json",{"metrics":{"route__drc_errors":count}})
    data = record.read(tmp_path,inputs.RELEASE)
    assert (data["probe_drt"],data["outer_drt"],data["post_antenna_drt"])==(3,2,0)
    assert data["version"]=="3.1.0" and "before" not in data and "after" not in data
    assert "post_antenna_drt" not in record.read(tmp_path)
