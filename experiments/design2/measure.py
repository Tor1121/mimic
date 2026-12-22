"""Extract a density row from a LibreLane run, never from the repair probe."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re

SLOW = "nom_slow_1p08V_125C"
FAST = "nom_fast_1p32V_m40C"
TYP = "nom_typ_1p20V_25C"
KEYS = {
    "setup_ns": "timing__setup__ws__corner:" + SLOW,
    "hold_ns": "timing__hold__ws__corner:" + FAST,
    "cells": "design__instance__count__stdcell",
    "area_um2": "design__instance__area__stdcell",
    "macro_um2": "design__instance__area__macros",
    "wire_um": "route__wirelength",
    "drc": "route__drc_errors",
    "antenna": "antenna__violating__nets",
    "antenna_pins": "antenna__violating__pins",
    "open": "design__critical_disconnected_pin__count",
    "disconnected": "design__disconnected_pin__count",
    "slew": "design__max_slew_violation__count",
    "cap": "design__max_cap_violation__count",
    "fanout": "design__max_fanout_violation__count",
    "setup_fail": "timing__setup_vio__count",
    "hold_fail": "timing__hold_vio__count",
    "grid": "design__power_grid_violation__count",
}


def read(path):
    if path.is_file():
        return path.read_bytes()
    with gzip.open(str(path) + ".gz", "rb") as data:
        return data.read()


def step(run, name):
    folder, = run.glob("[0-9]*-" + name)
    return folder


def settings(run):
    config = json.loads(read(run / "resolved.json"))
    if abs(config["CLOCK_PERIOD"] - 1e9 / 48e6) > 1e-6:
        raise ValueError("Expected a 48 MHz build")
    for key, expected in {"OPENROAD_THREADS": 5, "DRT_OPT_ITERS": 60}.items():
        if config[key] != expected:
            raise ValueError(f"Unexpected {key} setting in {run}")
    return config


def ir_step(run):
    # Reject both a mixed archive and a substituted IR step on dev4.
    version = settings(run).get("meta", {}).get("librelane_version")
    name = "openroad-irdropreport" if version == "3.1.0.dev4" else "mimic-openroad-irdropreport"
    ir, = run.glob("[0-9]*-openroad-irdropreport")
    if ir.name.split("-", 1)[1] != name:
        raise ValueError("Unexpected IR step for this LibreLane version")
    return ir


def measurements(run, ir_run=None, placement_run=None):
    config = settings(run)
    for companion in (ir_run, placement_run):
        if companion is None:
            continue
        other = settings(companion)
        if other.get("meta", {}).get("librelane_version") != config.get("meta", {}).get("librelane_version"):
            raise ValueError("Different LibreLane versions")
        for key in ("DESIGN_NAME", "PL_TARGET_DENSITY_PCT", "CLOCK_PERIOD"):
            if other[key] != config[key]:
                raise ValueError(f"Different {key} in {run} and {companion}")
    place = step(placement_run or run, "openroad-globalplacement")
    log = read(place / "openroad-globalplacement.log").decode()
    initial = re.search(r"Placement target density:\s+([\d.]+)", log)
    best = re.search(r"Target density at minimum routing congestion:\s+([\d.]+)", log)
    row = dict(request=config["PL_TARGET_DENSITY_PCT"], initial=round(float(initial[1]) * 100, 2),
               least_congested=round(float(best[1]) * 100, 2) if best else None)
    sta = step(run, "openroad-stapostpnr")
    timing_state = json.loads(read(sta / "state_out.json"))
    data = timing_state["metrics"]
    for field, key in KEYS.items():
        row[field] = data[key]

    ir = ir_step(ir_run or run)
    if ir_run is None and json.loads(read(ir / "state_in.json")) != timing_state:
        raise ValueError("The IR step did not start from the timing step's output")
    power = json.loads(read(ir / "state_out.json"))["metrics"]
    if any(power[key] != data[key] for key in KEYS.values()):
        raise ValueError("IR and timing results refer to different routes")
    report = read(ir / "irdrop.rpt").decode()
    for net in ("VPWR", "VGND"):
        drop = power[f"design_powergrid__drop__worst__net:{net}__corner:{TYP}"]
        row[net + "_mV"] = round(1000 * drop, 6)
        row[net + "_connected"] = f"All shapes on net {net} are connected." in report

    final = run / "final"
    for format_ in ("nl", "def"):
        views = list((final / format_).glob("*." + ("nl.v" if format_ == "nl" else "def") + "*"))
        if len(views) == 1:
            raw = read(views[0].with_suffix("") if views[0].suffix == ".gz" else views[0])
            row[format_ + "_sha256"] = hashlib.sha256(raw).hexdigest()
    if (final / "metrics.json").exists():
        final_metrics = json.loads(read(final / "metrics.json"))
        for key in ("design__lvs_error__count", "magic__drc_error__count", "magic__illegal_overlap__count"):
            if key in final_metrics:
                row[key] = final_metrics[key]
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="runs/wokwi directory")
    parser.add_argument("--ir-run", type=Path, help="IR step resumed from the very same route")
    parser.add_argument("--placement-run", type=Path, help="Original placement if routing was resumed")
    args = parser.parse_args()
    print(json.dumps(measurements(args.run, args.ir_run, args.placement_run), indent=2))
