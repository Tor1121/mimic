# SPDX-License-Identifier: Apache-2.0
"""Fail closed on a missing step, mixed flow, or modified SRAM check view."""
import json
from pathlib import Path
import subprocess
import sys

from clock_report import report as clock_report
from overlaps import inspect as inspect_overlaps

VERSION = "3.1.0.dev4"
MACRO = "RM_IHPSG13_1P_1024x16_c2_bm_bist"
PDK = "ihp-sg13cmos5l"
BASE = {"+OpenROAD.GeneratePDN": "Project.ExtendPowerStripes",
        "+Project.ExtendPowerStripes": "Mimic.CheckPowerGrid",
        "+OpenROAD.CTS": "Mimic.CheckClockGates"}
ROUTE = {"-OpenROAD.DetailedRouting": "Project.RepairRouting"}
HOLD = {"-OpenROAD.DetailedRouting": "Project.RestoreObstructions",
        "+Project.RestoreObstructions": "Project.HoldReserve"}


def read(path):
    return json.loads(path.read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def configuration(config, held=False, *, geometry=False):
    meta = config["meta"]
    require(meta["librelane_version"] == VERSION and config["PDK"] == PDK, "Wrong flow")
    require(meta["substituting_steps"] == BASE | (HOLD if held else ROUTE), "Unexpected substitution")
    for option in ("RUN_IRDROP_REPORT", "RUN_LVS", "ERROR_ON_PDN_VIOLATIONS",
                   "ERROR_ON_LVS_ERROR", "ERROR_ON_TR_DRC"):
        require(config[option] is True, option)
    # Historical compatibility runs used the stock hard stop. All releases
    # run the independent geometry check and retain the raw Magic count.
    require(config["ERROR_ON_ILLEGAL_OVERLAPS"] is (not geometry), "Wrong overlap policy")
    if geometry:
        require(config["RUN_ANTENNA_REPAIR"] is True and config["RUN_MAGIC_DRC"] is True, "Disabled physical check")
    require(config["MAGIC_EXT_USE_GDS"] is False, "Expected extraction from LEF and DEF")
    lef = str(Path(config["PDK_ROOT"])/PDK/"libs.ref/sg13cmos5l_sram/lef"/(MACRO+".lef"))
    require(config["MACROS"][MACRO]["lef"] == [lef], "Unexpected macro LEF")
    return lef


def completed(run, step, lef=None):
    name = step.lower().replace(".", "-")
    directory, = run.glob("[0-9]*-" + name)
    meta = read(directory/"config.json")["meta"]
    require(meta["step"] == step and meta["librelane_version"] == VERSION, step)
    if lef:
        env = (directory/"_env.tcl").read_text()
        lines = [s for s in env.splitlines() if s.startswith("set ::env(MACRO_LEFS) ")]
        require(lines == ["set ::env(MACRO_LEFS) " + lef] and "MIMIC_CHECK_LEF" not in env, step)
    return read(directory/"state_out.json")


def verify(folder):
    evidence = folder/"evidence"
    run = folder/"chip/runs/wokwi"
    held = (evidence/"selection.json").exists()
    config = read(run/"resolved.json")
    lef = configuration(config, held, geometry=True)
    layout = folder/"chip/verif/layout"
    gds, = config["MACROS"][MACRO]["gds"]
    subprocess.run([sys.executable, "-B", layout/"macro_supply.py", "map", "--verify",
                    lef, gds, layout/(MACRO+".supply.json")], stdout=sys.stderr, check=True)
    if held:
        for step in HOLD.values():
            completed(run, step)
        require(read(evidence/"compare.json")["pins_checked"] > 0, "No verified delays")
    else:
        completed(run, "Project.ExtendPowerStripes")
        grid = completed(run, "Mimic.CheckPowerGrid", lef)
        require(grid["metrics"]["design__power_grid_violation__count"] == 0, "Post-stripe grid")
        completed(run, "OpenROAD.CTS")
        completed(run, "Mimic.CheckClockGates")
        completed(run, "Project.RepairRouting")
        repair, = run.glob("*-project-repairrouting")
        read(repair/"guides/state_out.json")
        read(repair/"trial-metrics.json")
        if (repair/"apply").exists():
            read(repair/"apply/state_out.json")
    for step in ("OpenROAD.IRDropReport", "Magic.SpiceExtraction"):
        completed(run, step, lef)
    for step in ("Checker.IllegalOverlap", "Netgen.LVS", "Checker.LVS"):
        completed(run, step)
    fresh = folder/"chip/runs/grid"
    require(configuration(read(fresh/"resolved.json"), held, geometry=True) == lef, "Recheck used different LEF")
    completed(fresh, "Mimic.CheckPowerGrid", lef)
    grid = read(evidence/"grid.json")
    require(grid["VPWR"] == grid["VGND"] == grid["grid"] == 0, "Final grid")
    collection = read(evidence/"collection.json")
    require({"measure", "corners", "completion", "latches", "supply", "macro_drc", "overlaps"}
            <= collection.keys() and not any(collection.values()), "Incomplete physical checks")
    m = read(evidence/"measure.json")
    overlaps = inspect_overlaps(folder/"chip", run)
    require(overlaps["entries"] == m["magic__illegal_overlap__count"]
            and overlaps["def_sha256"] == m["def_sha256"], "Different overlap measurement")
    for key in ("drc", "open", "antenna", "antenna_pins", "grid", "design__lvs_error__count"):
        require(m[key] == 0, key)
    for rail in ("VPWR", "VGND"):
        require(m[rail+"_connected"] and 0 <= m[rail+"_mV"] < float("inf"), rail)
    require((evidence/"exit.code").read_text().strip() == "0", "Flow did not finish cleanly")
    ordinary = read(evidence/"placement/original.json") if held else None
    clocks = clock_report(run, read(evidence/"config_merged.json"), ordinary)
    return dict(clock_report=clocks, librelane=VERSION, pdk=(evidence/"pdk.txt").read_text().strip(), lef=lef,
                held=held, initial=m["initial"], odb=grid["odb_sha256"], overlaps=overlaps)


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]).resolve()), indent=2))
