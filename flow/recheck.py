#!/usr/bin/env python3
"""Trial: repeat the memory checks on a finished layout.

    flow/recheck.py prepare BUILD    write recheck/state.json and src/config_recheck.json
    flow/recheck.py report BUILD     judge the results, exit 1 on any fault
"""
import hashlib
import json
import re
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
    # Its paths are relative to src/, so the new file stays there.
    Path("src/config_recheck.json").write_text(json.dumps(config, indent=2))
    for key in ("def", "gds", "pnl"):
        print(key, sha(state[key]))
    print("layout built with:", json.loads((run.parent / "resolved.json").read_text())["meta"].get("librelane_version"))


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
    want = json.loads(next(Path("verif/layout").glob("*.supply.json")).read_text())
    print("outline read:", *lefs)
    if len(lefs) != 1 or sha(*lefs) != want["lef_sha256"]:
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
    print("\nRESULT:", "PASS" if not faults else "FAIL\n  " + "\n  ".join(faults))
    sys.exit(bool(faults))


{"prepare": prepare, "report": report}[sys.argv[1]](sys.argv[2])
