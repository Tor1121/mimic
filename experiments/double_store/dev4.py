# SPDX-License-Identifier: Apache-2.0
"""Reject check-only abstracts and verify the selected toolchain."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys

from grid import check_grid
from hashlib import sha256

NAME = "RM_IHPSG13_1P_1024x32_c2_bm_bist"
VERSION = "3.1.0.dev4"
PDK = "89d42ee6d2fd9b50b86a1aada6fee6673c3e6008"
PILOT_CONFIG_SHA = "a4a28d3dd51c5ae63e6cfaffbd3190d5fe611968d49d19382ee1308941605044"
CHECKER_SHA = "9ba746a9edc5729b6dff20efd3968782539efee95637763866678b9ffe0d5887"
CORNER_FILES = {
    "src/librelane_plugin_mimic_repair.py": "0c3def0daa2683e062a3083b9c86b91dbffff06ca2e9f5449d0688818d832697",
    "verif/layout/corner.tcl": "247b38656fb49bbe85851fc1478b947e15bcec0ffab95b5bfeed90cf562878f9",
}


def has_corner_fix():
    return all(Path(name).is_file() and sha256(Path(name).read_bytes()).hexdigest() == digest
               for name, digest in CORNER_FILES.items())


def load(path):
    return json.loads(Path(path).read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def config(*, launch=True):
    path = Path("src/config_merged.json")
    data = load(path)
    steps = data["meta"]["substituting_steps"]
    require(steps["+OpenROAD.GeneratePDN"] == "Project.ExtendPowerStripes" and
            steps["+Project.ExtendPowerStripes"] == "Mimic.CheckPowerGrid" and
            steps["-OpenROAD.DetailedRouting"] == "Project.RepairRouting", steps)
    require("OpenROAD.IRDropReport" not in steps and "Magic.SpiceExtraction" not in steps
            and data["RUN_IRDROP_REPORT"] and data.get("RUN_LVS", True), steps)
    # The original pilot predates this setting. Only read its saved default.
    if launch or sha256(path.read_bytes()).hexdigest() != PILOT_CONFIG_SHA:
        size = data.get("CTS_SINK_CLUSTERING_SIZE")
        require(type(size) is int and size == 7, "Expected CTS_SINK_CLUSTERING_SIZE=7")
    if launch:
        require(has_corner_fix(), "Missing dev4 timing setup recorder (92d4f51b)")
        require(data.get("ERROR_ON_ILLEGAL_OVERLAPS") is False, "Check the dev4 overlap setting")
        require((data.get("CTS_APPLY_NDR"), data.get("GRT_OVERFLOW_ITERS", 50))
                in (("none", 50), ("half", 5)), "Unexpected clock routing configuration")
        require(sha256(Path("verif/layout/macro_supply.py").read_bytes()).hexdigest() == CHECKER_SHA,
                "Wrong supply checker")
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
    lef = config(launch=False)
    requested = load("src/config_merged.json")
    for key, default in (("CTS_APPLY_NDR", "half"), ("GRT_OVERFLOW_ITERS", 50),
                         ("CTS_SINK_CLUSTERING_SIZE", None)):
        expected = requested.get(key, default)
        require(type(data[key]) is type(expected) and data[key] == expected, f"Changed {key}")
    require(data["MACROS"][NAME]["lef"] == [str(lef)], "Resolved LEF changed")
    require(data["RUN_IRDROP_REPORT"] and data["RUN_LVS"] and data["ERROR_ON_LVS_ERROR"]
            and data["RUN_MAGIC_DRC"] and data["RUN_ANTENNA_REPAIR"] and data["ERROR_ON_TR_DRC"],
            "Required check disabled")
    for path in run.glob("*/config.json"):
        step = load(path)
        require(step["meta"]["librelane_version"] == VERSION, path)
        for key in ("CTS_APPLY_NDR", "GRT_OVERFLOW_ITERS", "CTS_SINK_CLUSTERING_SIZE"):
            if key in step:
                require(type(step[key]) is type(data[key]) and step[key] == data[key], f"Changed {key} in {path}")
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


def feedback_check(run):
    data = resolved(run)
    extraction, state = finished(run, "Magic.SpiceExtraction")
    feedback = extraction / "feedback.txt"
    placement, = (run / "final/def").glob("*.def")
    source = Path(load(extraction / "state_in.json")["def"])
    require(not data["MAGIC_EXT_USE_GDS"] and source.resolve().is_relative_to(run.resolve())
            and source.read_bytes() == placement.read_bytes(), "Wrong extraction DEF")
    require(feedback.resolve().parent == extraction.absolute(), "Foreign extraction feedback")
    supply = Path(f"verif/layout/{NAME}.supply.json")
    gds, = data["MACROS"][NAME]["gds"]
    require(sha256(Path(gds).read_bytes()).hexdigest() == load(supply)["gds_sha256"], "GDS digest")
    checker_path = Path("verif/layout/macro_supply.py")
    if data["ERROR_ON_ILLEGAL_OVERLAPS"] is not False:
        checker_path = Path("audit") / checker_path
    require(sha256(checker_path.read_bytes()).hexdigest() == CHECKER_SHA, "Wrong supply checker")
    result = subprocess.run([sys.executable, "-B", checker_path, "overlaps", placement,
                             feedback, supply], text=True, stdout=subprocess.PIPE)
    require(result.returncode == 0, result.stdout)
    count = feedback.read_text().count("feedback add")
    metric = "magic__illegal_overlap__count"
    require(result.stdout.startswith(f"{count} overlap entries,") and
            count == state["metrics"][metric] == load(run / "final/metrics.json")[metric],
            "Incomplete overlap report")
    # The pilot had already loaded the default. Verify its separate checker
    # replay against that exact extraction without changing the original run.
    checker_run = run
    if data["ERROR_ON_ILLEGAL_OVERLAPS"] is not False:
        checker_run = run.parent / "overlap"
        require(resolved(checker_run) == dict(data, ERROR_ON_ILLEGAL_OVERLAPS=False),
                "Only the overlap flag can change for the replay")
    checker, checked = finished(checker_run, "Checker.IllegalOverlap")
    require(load(checker / "config.json")["ERROR_ON_ILLEGAL_OVERLAPS"] is False
            and load(checker / "state_in.json") == state == checked, "Wrong overlap checker state")
    return dict(overlaps=result.stdout.strip(), feedback_sha256=sha256(feedback.read_bytes()).hexdigest())


def clock_results(sta, state, final, corners):
    results = {}
    for corner in corners:
        row = {}
        for measure, mode in (("setup", "max"), ("hold", "min")):
            slack = f"timing__{measure}__ws__corner:{corner}"
            skew = f"clock__skew__worst_{measure}__corner:{corner}"
            for key in (slack, skew):
                require(math.isfinite(state[key]) and state[key] == final[key], key)
            report = (sta / corner / f"skew.{mode}.rpt").read_text()
            value, kind, label = report.strip().splitlines()[-1].split()
            require(corner in report and (kind, label) == (measure, "skew") and
                    math.isclose(float(value), state[skew], rel_tol=1e-5, abs_tol=1e-6), skew)
            row[measure + "_ns"] = state[slack]
            row[measure + "_skew_ns"] = state[skew]
        results[corner] = row
    return results


def inspect(early=False):
    run = Path("runs/wokwi")
    settings = resolved(run)
    _, stripes = finished(run, "Project.ExtendPowerStripes")
    grid, _ = finished(run, "Mimic.CheckPowerGrid")
    require(load(grid / "state_in.json") == stripes, "Grid did not use the extended stripes")
    row = dict(librelane=VERSION, pdk=PDK, early_grid=check_grid(grid))
    row["corner_fix_92d4f51b"] = has_corner_fix()
    for key in ("CTS_APPLY_NDR", "GRT_OVERFLOW_ITERS", "CTS_SINK_CLUSTERING_SIZE"):
        row[key] = settings[key]
    if early:
        return row
    row.update(feedback_check(run))
    repair, _ = finished(run, "Project.RepairRouting")
    guides = repair / "guides"
    require(load(guides / "config.json")["meta"]["step"] == "Mimic.AvoidSRAM", guides)
    require("odb" in load(guides / "state_out.json"), "Guide step did not finish")
    timing_step, sta = finished(run, "OpenROAD.STAPostPNR")
    row["post_route"] = clock_results(timing_step, sta["metrics"], load(run / "final/metrics.json"),
                                      settings["STA_CORNERS"])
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
    parser.add_argument("action", choices=["config", "resolved", "early", "overlaps", "final"])
    action = parser.parse_args().action
    if action == "config":
        print(config())
    elif action == "resolved":
        print(resolved(Path("runs/wokwi"))["meta"])
    elif action == "overlaps":
        print(json.dumps(feedback_check(Path("runs/wokwi")), indent=2))
    else:
        print(json.dumps(inspect(action == "early"), indent=2))
