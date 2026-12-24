# SPDX-License-Identifier: Apache-2.0
"""Measure Metal1 and Metal2 on one saved E2 placement, without changing CTS."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re

from physical import clock_rule, dev4, digest, load, require, source
from checkpoint import paths


POLICY = dict(CTS_APPLY_NDR="none", GRT_OVERFLOW_ITERS=50)
METAL1 = dict(RT_MIN_LAYER="Metal1", RT_CLOCK_MIN_LAYER="Metal2")
METAL2 = dict(RT_MIN_LAYER="Metal2", RT_CLOCK_MIN_LAYER=None)
LIMITS = dict(RT_MAX_LAYER="Metal4", RT_CLOCK_MAX_LAYER=None,
              GRT_ADJUSTMENT=.30, GRT_LAYER_ADJUSTMENTS=[0] * 5)


def control(parent, trial, receipt):
    require(source(parent) == source(trial), "Different circuits")
    require((trial / "evidence/dev4.json").is_file(), "Apply the dev4 fixes before routing")
    require(clock_rule.settings(parent) == clock_rule.inputs(trial / "evidence") == POLICY, "Clock rule")
    chip = parent / "chip"
    run = chip / "runs/wokwi"
    stage, = run.glob("*-openroad-globalrouting")
    before = stage / "state_in.json"
    saved = load(receipt)
    require(saved["step"] == stage.name, "Wrong checkpoint")
    require(all(digest(parent / n) == h for n, h in saved["files"].items()), "Changed routing input")
    state = load(before)
    require(state.pop("metrics")[dev4.GRID] == 0, "Missing grid check")
    previous, = run.glob("*-openroad-stamidpnr-2/state_out.json")
    require(before.read_bytes() == previous.read_bytes(), "Broken pre-route handoff")
    for p in (previous, before, stage / "config.json", run / "resolved.json", *paths(state)):
        require(saved["files"][str(p.relative_to(parent))] == digest(p), "Checkpoint " + str(p))
    expected = load(run / "resolved.json")
    dev4.validate(expected, resolved=True, classify=True)
    require(all(expected[k] == v for k, v in (LIMITS | METAL2 | POLICY).items()), "Control limits")
    original = chip / "src/config_merged.json"
    require(original.read_bytes() == (trial / "chip/src/config_merged.json").read_bytes(), "Different config")
    require(not set(METAL1).intersection(load(original)), "Preexisting layer change")
    return stage, before, expected, load(original)


def layers(step):
    log = (step / "openroad-globalrouting.log").read_text()
    _, report = log.split("[INFO GRT-0096] Final congestion report:")
    rows = re.findall(r"^(Metal\d+|Total)\s+(\d+)\s+(\d+)\s+[\d.]+%\s+"
                      r"(\d+) / +(\d+) / +(\d+)\s*$", report, re.M)
    require([r[0] for r in rows] == ["Metal1", "Metal2", "Metal3", "Metal4", "Total"], "Missing layer")
    return {r[0]: dict(zip(("resource", "demand", "hmax", "vmax", "overflow"), map(int, r[1:]))) for r in rows}


def changed(config, old, new, overrides):
    return json.loads(json.dumps(config).replace(str(old), str(new))) | overrides


def record(parent, trial, receipt, mode, after=False):
    step, before, resolved, base = control(parent, trial, receipt)
    override = METAL1 if mode == "m1" else {}
    chip = trial / "chip"
    tag = "fixed-" + mode
    path = chip / "src" / (tag + ".json")
    config = base | override
    dev4.validate(config, classify=True)
    if not after:
        with path.open("x") as f:
            print(json.dumps(config, indent=2), file=f)
        return str(before)
    run = chip / "runs" / tag
    target, = run.glob("*-openroad-globalrouting")
    require(run.with_suffix(".exit").read_text().strip() == "0", "Global routing failed")
    require(load(path) == config, "Changed build input")
    require(load(run / "resolved.json") == changed(resolved, parent / "chip", chip, override),
            "Another resolved setting changed")
    require(load(target / "config.json") == changed(load(step / "config.json"), parent / "chip", chip, override),
            "Another routing setting changed")
    require((target / "state_in.json").read_bytes() == before.read_bytes(), "Moved input")
    require(load(target / "state_out.json")["metrics"][dev4.GRID] == 0, "Grid changed")
    dev4.validate(load(run / "resolved.json"), resolved=True, classify=True)
    reports = []
    for folder, limits in ((step, METAL2), (target, METAL1 if mode == "m1" else METAL2)):
        values = clock_rule.read_global(folder, POLICY)
        data = layers(folder)
        require((data["Metal1"]["resource"] > 0) == (limits == METAL1), "Metal1 capacity")
        require(values["ndr_drops"] == 0, "Unexpected clock relaxation")
        reports.append(dict(**values, limits=limits, layers=data, config=digest(folder / "config.json"),
                            state=digest(folder / "state_out.json")))
    require(reports[0]["nets"] == reports[1]["nets"], "Different routed net count")
    return json.dumps(dict(scope="Same post-CTS placement. No detailed routing or extracted timing.",
                           version=dev4.identify(), density=resolved["PL_TARGET_DENSITY_PCT"],
                           checkpoint=digest(receipt), state_sha256=digest(before),
                           odb_sha256=digest(Path(load(before)["odb"])), control=reports[0], trial=reports[1],
                           saved_overflow=reports[0]["overflow"] - reports[1]["overflow"]), indent=2)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for name in ("parent", "trial", "receipt"):
        p.add_argument(name, type=Path)
    p.add_argument("mode", choices=["m1", "m2"])
    p.add_argument("--after", action="store_true")
    a = p.parse_args()
    print(record(a.parent.resolve(), a.trial.resolve(), a.receipt.resolve(), a.mode, a.after))
