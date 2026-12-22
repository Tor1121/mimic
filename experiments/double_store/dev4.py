# SPDX-License-Identifier: Apache-2.0
"""Reject check-only abstracts and verify the selected toolchain."""
import json
import os
from pathlib import Path

from grid import check_grid
from hashlib import sha256

NAME = "RM_IHPSG13_1P_1024x32_c2_bm_bist"
VERSION = "3.1.0.dev4"
PDK = "89d42ee6d2fd9b50b86a1aada6fee6673c3e6008"


def load(path):
    return json.loads(Path(path).read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def config():
    data = load("src/config_merged.json")
    steps = data["meta"]["substituting_steps"]
    require(steps["+OpenROAD.GeneratePDN"] == "Project.ExtendPowerStripes" and
            steps["+Project.ExtendPowerStripes"] == "Mimic.CheckPowerGrid" and
            steps["-OpenROAD.DetailedRouting"] == "Project.RepairRouting", steps)
    require("OpenROAD.IRDropReport" not in steps and "Magic.SpiceExtraction" not in steps
            and data["RUN_IRDROP_REPORT"] and data.get("RUN_LVS", True), steps)
    pdk = Path(os.environ["PDK_ROOT"]).resolve()
    require(pdk.name == PDK, "Expected dev4 kit revision")
    relative = f"libs.ref/sg13cmos5l_sram/lef/{NAME}.lef"
    require(data["MACROS"][NAME]["lef"] == ["pdk_dir::" + relative], "Changed outline")
    lef = pdk / "ihp-sg13cmos5l" / relative
    mapped = load(f"verif/layout/{NAME}.supply.json")
    require(sha256(lef.read_bytes()).hexdigest() == mapped["lef_sha256"], "LEF digest")
    return lef


def resolved(run):
    data = load(run / "resolved.json")
    require(data["meta"]["librelane_version"] == VERSION, "Expected a dev4 layout")
    lef = config()
    require(data["MACROS"][NAME]["lef"] == [str(lef)], "Resolved LEF changed")
    require(data["RUN_IRDROP_REPORT"] and data["RUN_LVS"] and data["RUN_MAGIC_DRC"],
            "Required check disabled")
    for path in run.glob("*/config.json"):
        step = load(path)
        require(step["meta"]["librelane_version"] == VERSION, path)
        if step.get("MACROS"):
            require(step["MACROS"][NAME]["lef"] == [str(lef)], path)
    for path in run.glob("*/_env.tcl"):
        env = path.read_text()
        require("MIMIC_CHECK_LEF" not in env and "mimic_check.lef" not in env, path)
        for line in env.splitlines():
            if "env(MACRO_LEFS)" in line:
                require(line.split()[-1].strip('{}"') == str(lef), line)
    return data


def finished(run, name):
    step, = run.glob("*-" + name.lower().replace(".", "-"))
    require(load(step / "config.json")["meta"]["step"] == name, step)
    return step, load(step / "state_out.json")


def inspect(early=False):
    run = Path("runs/wokwi")
    resolved(run)
    _, stripes = finished(run, "Project.ExtendPowerStripes")
    grid, _ = finished(run, "Mimic.CheckPowerGrid")
    require(load(grid / "state_in.json") == stripes, "Grid did not use the extended stripes")
    row = dict(librelane=VERSION, pdk=PDK, early_grid=check_grid(grid))
    if early:
        return row
    repair, _ = finished(run, "Project.RepairRouting")
    guides = repair / "guides"
    require(load(guides / "config.json")["meta"]["step"] == "Mimic.AvoidSRAM", guides)
    require("odb" in load(guides / "state_out.json"), "Guide step did not finish")
    _, sta = finished(run, "OpenROAD.STAPostPNR")
    ir, power = finished(run, "OpenROAD.IRDropReport")
    require(load(ir / "state_in.json") == sta, "Timing and IR used different layouts")
    report = (ir / "irdrop.rpt").read_text()
    for net in ("VPWR", "VGND"):
        require(f"All shapes on net {net} are connected." in report, net)
        key = f"design_powergrid__drop__worst__net:{net}__corner:nom_typ_1p20V_25C"
        row[net + "_mV"] = power["metrics"][key] * 1000
    finished(run, "Magic.SpiceExtraction")
    _, lvs = finished(run, "Netgen.LVS")
    finished(run, "Checker.LVS")
    require(lvs["metrics"]["design__lvs_error__count"] == 0, "LVS failed")
    row["lvs_errors"] = 0
    for measure, corner in (("setup", "nom_slow_1p08V_125C"), ("hold", "nom_fast_1p32V_m40C")):
        key = f"timing__{measure}__ws__corner:{corner}"
        require(sta["metrics"][key] == power["metrics"][key], key)
        row[measure + "_ns"] = sta["metrics"][key]
    return row


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["config", "resolved", "early", "final"])
    action = parser.parse_args().action
    if action == "config":
        print(config())
    elif action == "resolved":
        print(resolved(Path("runs/wokwi"))["meta"])
    else:
        print(json.dumps(inspect(action == "early"), indent=2))
