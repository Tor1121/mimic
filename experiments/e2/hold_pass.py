# SPDX-License-Identifier: Apache-2.0
"""Prepare a separate hold attempt from a reviewed layout and its six path reports."""
from argparse import ArgumentParser
import json
from pathlib import Path
import shutil
import subprocess
import sys

from physical import HERE, digest, dev4, load, require, review
from latches import synthesis
import delay
import hold_paths
from reserve import choose, stage


def endpoints(sta, corners, threshold):
    """Recompute the selection from the printed paths at all three corners."""
    table, hashes = {}, {}
    for corner in hold_paths.CORNERS:
        for mode, metric in hold_paths.SPECS:
            path = sta / corner / (mode + ".rpt")
            hashes[path.relative_to(sta).as_posix()] = digest(path)
            table[corner, mode], _ = hold_paths.scan(path.read_bytes(), corner, mode, corners[corner][metric])
    usual = [table[choose.FAST, "min"], table[choose.SLOW, "max"]]
    worst = [hold_paths.combine(table[c, mode] for c in hold_paths.CORNERS) for mode in ("min", "max")]
    selected, all_corners = [choose.select(*rows, threshold, .400, paired=True) for rows in (usual, worst)]
    require(selected == all_corners, "Worst-corner endpoints change the delay plan")
    require(selected, "No short path needs the proposed repair")
    return hold_paths.pin_list(selected), hashes


def check_inputs(work):
    meta, chip = work / "evidence", work / "chip"
    previous = load(meta / "placement/original.json")
    spec = load(HERE / "identity.json")
    require(previous["toolchain"] == dev4.identify() and not previous["power"]["resumed"] and
            all(v == 0 for v in previous["reported_checks"].values()), "Unreviewed parent")
    require(previous["synth_sha256"] == digest(synthesis(chip)), "Different synthesis reference")
    select = load(meta / "selection.json")
    leaf = load(HERE / ("dev4.json" if (meta / "dev4.json").exists() else "leaf.json"))
    require(select["base"] == previous["staged_tree"] == leaf["layer"][2] and
            select["src"] == previous["source"] == leaf["src"] and
            previous["src"] == spec["src"], "Different source")
    config = load(meta / "config_merged.json")
    require(select["request"] == previous["requested"] == config["PL_TARGET_DENSITY_PCT"], "Placement")
    require(previous["initial"] == select["request"], "Different initial placement density")
    for name in ("selection.json", "reserve-pins.txt", "reserve.json"):
        require(digest(chip / name) == digest(meta / name), name)
    for name in ("reserve.tcl", "librelane_plugin_reserve.py"):
        require(digest(chip / name) == digest(stage.HERE / name), name)
    require(digest(chip / "reserve-pins.txt") == select["selection_sha256"], "Changed delay list")
    overlay = load(chip / "reserve.json")
    require(stage.overlay(config) == overlay, "Changed reserve configuration")
    dev4.validate(overlay, resume=True, classify=True)
    initial = load(chip / "initial.json")
    require(set(initial) == set(stage.INPUTS) | {"metrics"}, "Wrong starting views")
    require(digest(chip / "initial.json") == (meta / "initial.sha256").read_text().strip(), "Initial state")
    for name in stage.INPUTS:
        path, = (chip / "inputs" / name).iterdir()
        require(str(path) == initial[name] and digest(path) == select["inputs_sha256"][name] ==
                previous["verified_sha256"][name], "Changed input " + name)


def check_final(work):
    chip, meta = work / "chip", work / "evidence"
    check_inputs(work)
    compare = json.loads(subprocess.check_output([sys.executable, "-B", stage.HERE / "verify.py",
                                                 chip, chip / "runs/wokwi"]))
    selected = load(meta / "selection.json")
    require(compare == load(meta / "compare.json") and compare["pins_checked"] == selected["selected"] > 0,
            "Unverified hold change")
    require(compare["positions_checked"] == compare["original_cells_checked"] > 0 and compare["added"],
            "Missing delay cells")
    require(load(meta / "verified.json")["verified_sha256"]["sdc"] == selected["inputs_sha256"]["sdc"],
            "New timing constraints")
    return dict(comparison=compare, original=selected["inputs_sha256"], pins=selected["selection_sha256"],
                guard_ns=selected["guard_ns"], reset_guard_ns=selected["reset_guard_ns"])


def prepare(base, work, threshold):
    receipt = review(base)
    require(receipt == load(base / "evidence/e2.json"), "Not the reviewed parent")
    require(receipt["min_setup_ns"] >= .50, "Resolve setup before adding delay")
    chip, meta = work / "chip", work / "evidence"
    sta, = (base / "chip/runs/wokwi").glob("*-openroad-stapostpnr")
    pins, hashes = endpoints(sta, receipt["corners"], threshold)
    selection = delay.prepare(base, work, threshold, .400)
    require((chip / "reserve-pins.txt").read_bytes() == pins and selection["report_hashes"] == hashes,
            "Different path selection")
    synth = synthesis(base / "chip")
    target = meta / "placement" / synth.parent.name
    target.mkdir()
    shutil.copyfile(synth, target / synth.name)
    (meta / "initial.sha256").write_text(digest(chip / "initial.json") + "\n")
    check_inputs(work)
    return selection


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("work", type=Path)
    p.add_argument("--threshold", type=float, default=.355)
    args = p.parse_args()
    print(json.dumps(prepare(args.base.resolve(), args.work.resolve(), args.threshold), indent=2))
