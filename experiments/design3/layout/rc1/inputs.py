# SPDX-License-Identifier: Apache-2.0
"""Build the one rc1 input from main. Forbid dev4 or placement overrides."""
import json
from pathlib import Path
import sys

VERSION = "3.1.0rc1"
RELEASE = "3.1.0"
KIT = "e73adb4045731ddec21634146d536380057f6a26"
BASIS = "b28388b3b1e3d49fcabc32c83ba64a982abfddc4"
SOURCE = "7239f6f45000627f9e97f9d0e987a4254d120329"
STEPS = {
    "+OpenROAD.GeneratePDN": "Project.ExtendPowerStripes",
    "+Project.ExtendPowerStripes": "Mimic.SRAMCheckPowerGrid",
    "-OpenROAD.DetailedRouting": "Project.RepairRouting",
    "OpenROAD.IRDropReport": "Mimic.OpenROAD.IRDropReport",
    "Magic.SpiceExtraction": "Mimic.Magic.SpiceExtraction",
}
FIXED = dict(CLOCK_PERIOD=20.833333, OPENROAD_THREADS=5, DRT_OPT_ITERS=60,
             DRT_ANTENNA_REPAIR_ITERS=6, DRT_ANTENNA_REPAIR_MARGIN=15,
             EXTEND_STRIPES_SRAM_ARRAY_EVERY_OTHER=True)
UNSET = ("CTS_APPLY_NDR", "CTS_SINK_CLUSTERING_SIZE", "CTS_SINK_CLUSTERING_MAX_DIAMETER",
         "RT_MIN_LAYER", "RT_CLOCK_MIN_LAYER", "PL_SKIP_INITIAL_PLACEMENT",
         "RUN_POST_GRT_RESIZER_TIMING", "GRT_RESIZER_SETUP_SLACK_MARGIN", "GRT_OVERFLOW_ITERS")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def check(cfg, resolved=False, version=VERSION):
    require(version in (VERSION, RELEASE), "Unrecognised tool version")
    require(cfg["meta"]["flow"] == "Classic" and cfg["meta"]["substituting_steps"] == STEPS,
            "Different repair or memory checks")
    for key, value in FIXED.items():
        require(cfg[key] == value, "Changed " + key)
    require(cfg["PL_TARGET_DENSITY_PCT"] == 49, "Wrong density")
    if resolved:
        require(cfg["meta"]["librelane_version"] == version and Path(cfg["PDK_ROOT"]).name == KIT
                and cfg["PDK"] == "ihp-sg13cmos5l", "Wrong image or PDK")
        if version==RELEASE:
            require(cfg["DRT_SEED"]==-1 and cfg["GRT_OVERFLOW_ITERS"]==50 and
                    all(cfg[k] is True for k in ("RUN_DRT","RUN_SPEF_EXTRACTION",
                        "RUN_MCSTA","RUN_MAGIC_STREAMOUT")),"Wrong release defaults or disabled check")
        require(cfg["CTS_APPLY_NDR"] == "half" and cfg["CTS_SINK_CLUSTERING_SIZE"] is None,
                "Unexpected clock defaults")
        require(cfg["RT_MIN_LAYER"] == "Metal2" and cfg["RT_MAX_LAYER"] == "Metal4",
                "Changed signal layers")
        for key in ("RUN_LVS", "RUN_IRDROP_REPORT", "RUN_MAGIC_DRC", "RUN_ANTENNA_REPAIR",
                    "ERROR_ON_LVS_ERROR", "ERROR_ON_PDN_VIOLATIONS", "ERROR_ON_TR_DRC",
                    "ERROR_ON_ILLEGAL_OVERLAPS"):
            require(cfg[key] is True, "Missing check " + key)
    else:
        for key in UNSET:
            require(key not in cfg, "Unexpected setting " + key)


def configure(text):
    old = '"PL_TARGET_DENSITY_PCT": 40,'
    require(text.count(old) == 1, "Expected main's original density")
    result = text.replace(old, '"PL_TARGET_DENSITY_PCT": 49,')
    cfg = json.loads(result)
    require(cfg == dict(json.loads(text), PL_TARGET_DENSITY_PCT=49), "Extra setting changed")
    check(cfg)
    return result


def prepare(chip):
    p = chip / "src/config_merged.json"
    reader = (chip / "verif/layout/strength.py").read_text()
    require(not (chip / "verif/layout/strength_setup.py").exists() and
            "+ read_liberty " in reader and "resolved.sdc" in reader and
            "strength_setup" not in reader, "Expected native timing reader alone")
    require("expected a routed internal signal on" in (chip / "src/mimic_repair.tcl").read_text(),
            "Missing repair guard")
    p.write_text(configure(p.read_text()))
    print("Checked main's settings with a single density change to 49, default clocks and native timing log")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
