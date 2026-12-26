#!/usr/bin/env python3
"""Repeat the checks that read the memory's outline (LEF) on a finished layout.

The build uses LibreLane 3.1.0. Its power-grid check takes a gap in the
outline for metal and stops, so inside the build three checks read a copy of
the outline with those gaps open. LibreLane 3.1.0.dev4 has no such false
alarm. There the same checks, and LVS, read the foundry's own file, on the
layout that will be manufactured. Nothing is placed, routed or changed.

    flow/recheck.py prepare BUILD    write recheck/state.json and src/config_recheck.json
    flow/recheck.py report BUILD     judge the results, exit 1 on any fault, and
                                     copy the reports to recheck/reports
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

STEPS = ["Mimic.LoadLayout", "Mimic.CheckPowerGrid", "OpenROAD.IRDropReport",
         "Magic.SpiceExtraction", "Netgen.LVS", "Checker.LVS"]
OUT = Path("recheck")
TOP = "tt_um_tor1121_mimic"


def final(build):
    (path,) = [p for p in Path(build).rglob("final") if p.is_dir() and (p / "metrics.json").exists()]
    return path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(build):
    run = final(build)
    one = lambda folder, end: str((run / folder / f"{TOP}.{end}").resolve(strict=True))
    state = {"nl": one("nl", "nl.v"), "pnl": one("pnl", "pnl.v"), "def": one("def", "def"),
             "gds": one("gds", "gds"), "sdc": one("sdc", "sdc"),
             "spef": {"nom_*": str((run / f"spef/nom/{TOP}.nom.spef").resolve(strict=True))},
             "metrics": {}}
    OUT.mkdir(exist_ok=True)
    (OUT / "state.json").write_text(json.dumps(state, indent=2))
    config = json.loads(Path("src/config_merged.json").read_text())
    config["meta"] = {"flow": STEPS}
    # Magic takes a stripe over a gap in the outline for an illegal overlap.
    # `report` judges each entry by the macro's real shapes instead.
    config["ERROR_ON_ILLEGAL_OVERLAPS"] = False
    # Its paths are relative to src/, so the new file stays there.
    Path("src/config_recheck.json").write_text(json.dumps(config, indent=2))
    for key in ("def", "gds", "pnl"):
        print(key, sha(state[key]))
    print("layout built with:", json.loads((run.parent / "resolved.json").read_text())["meta"].get("librelane_version"))


def foundry_outline(lef):
    """Is this file the foundry's outline of the memory it is named after? The
    repository has the hashes of two memories, so ask for this one by name."""
    known = Path("verif/layout") / (Path(lef).stem + ".supply.json")
    return known.is_file() and sha(lef) == json.loads(known.read_text())["lef_sha256"]


def report(build):
    run, faults = Path("runs/wokwi"), []
    states = sorted(run.glob("*/state_out.json"), key=lambda p: int(p.parent.name.split("-")[0]))
    done = [p.parent.name for p in states]
    print("steps done:", *done)
    if len(done) != len(STEPS):
        faults.append("not every step finished")
    metrics = json.loads(states[-1].read_text())["metrics"] if states else {}
    for key in sorted(metrics):
        if re.search("power_grid|powergrid|lvs|overlap", key):
            print(f"  {key:75s} {metrics[key]}")
    zero = ["design__power_grid_violation__count"] + [f"design__lvs_{k}__count" for k in (
        "error", "device_difference", "net_difference", "property_fail",
        "unmatched_device", "unmatched_net", "unmatched_pin")]
    faults += [f"{key} is {metrics.get(key)}" for key in zero if metrics.get(key) != 0]
    logs = "\n".join(p.read_text(errors="replace") for p in run.glob("*irdropreport/*.log"))
    for net in ("VPWR", "VGND"):
        ok = f"All shapes on net {net} are connected" in logs
        print(f"voltage-drop report, all {net} shapes connected: {ok}")
        if not ok:
            faults.append(f"{net} not shown as connected")
    if "PSM-0043" in logs or "PSM-0069" in logs:
        faults.append("the voltage-drop report printed PSM-0043 or PSM-0069")
    # Which outline did the checks read? It must be the foundry's file.
    lefs = {v for p in run.glob("*/config.json") for m in (json.loads(p.read_text()).get("MACROS") or {}).values() for v in m["lef"]}
    print("outline read:", *lefs)
    if len(lefs) != 1 or not foundry_outline(*lefs):
        faults.append("the checks did not read the foundry's outline")
    entries = next(iter(run.glob("*spiceextraction*/feedback.txt")), None)
    if entries is None:
        faults.append("no overlap report")
    else:
        judged = subprocess.run([sys.executable, "verif/layout/macro_supply.py", "overlaps",
                                 *map(str, (final(build) / "def").glob("*.def")), str(entries),
                                 *map(str, Path("verif/layout").glob("*.supply.json"))])
        if judged.returncode:
            faults.append("an overlap entry is not explained by an empty gap")
    version = json.loads((run / "resolved.json").read_text())["meta"].get("librelane_version")
    print("checked with:", version)
    if version != "3.1.0.dev4":
        faults.append("checked with another version")
    kept = OUT / "reports"
    kept.mkdir(parents=True, exist_ok=True)
    for pattern in ("*checkpowergrid*/*-grid-errors.rpt", "*irdropreport*/*.rpt", "*irdropreport*/*.log",
                    "*spiceextraction*/feedback.txt", "*netgen-lvs*/reports/lvs*.rpt"):
        found = sorted(run.glob(pattern))
        for path in found:
            step = path.relative_to(run).parts[0]
            shutil.copy(path, kept / f"{step}--{path.name}")
    print("reports kept:", *sorted(p.name for p in kept.iterdir()))
    print("\nRESULT:", "PASS" if not faults else "FAIL\n  " + "\n  ".join(faults))
    sys.exit(bool(faults))


if __name__ == "__main__":
    {"prepare": prepare, "report": report}[sys.argv[1]](sys.argv[2])
