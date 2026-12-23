# SPDX-License-Identifier: Apache-2.0
"""Adapt the original delay selection to a freshly staged experiment index."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import dev4
from restore import CURRENT, digest, load, require, toolchain
from reserve import stage


def index(chip):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=chip, text=True).strip()

    subprocess.run(["git", "diff", "--quiet"], cwd=chip, check=True)
    return git("write-tree"), git("write-tree", "--prefix=src/")


def adapted(index_dir, *, classify=False):
    """Derive the only allowed differences from the clean source index."""
    with TemporaryDirectory() as name:
        root = Path(name)
        keys = (*dev4.FILES, *dev4.UNCHANGED, "src/config.json")
        for key in keys:
            target = root/key
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(index_dir/key, target)
        dev4.adapt(root, classify=classify)
        return {key: (root/key).read_bytes() for key in keys}


def sources(base, work, record, revision):
    """Check both independent copies before reading any paths or choosing pins."""
    current = toolchain(record) == CURRENT
    changes = {}
    if current:
        classify = "overlap_review" in record["power"]
        changes = adapted(work/"index", classify=classify)
        require(record["reported_checks"].get("power") == 0 and
                record["power"]["resumed"] is False, "Need an ordinary checked dev4 layout")
    manifests = []
    for entry in (base, work):
        meta = entry/"evidence"
        require((meta/"toolchain.json").is_file() == current, "Mixed source profiles")
        if current:
            require(load(meta/"toolchain.json") == dev4.identify(), "Other source toolchain")
            manifest = load(meta/"flow-inputs.json")
            require(manifest == dev4.fingerprint(entry/"chip"), "Changed staged flow")
            cfg = load(entry/"chip/src/config_merged.json")
            dev4.validate(cfg, classify=classify)
            require(bool(cfg.get("PL_SKIP_INITIAL_PLACEMENT")) ==
                    ("librelane_plugin_groups.py" in manifest), "Mismatched placement inputs")
            manifests.append(manifest)
    if current:
        require(manifests[0] == manifests[1], "Different staged flow inputs")
        if dev4.GUIDE in manifests[0]:
            require(manifests[0][dev4.GUIDE] == dev4.GUIDE_DEV4, "Different guide planner")
            changes[dev4.GUIDE] = dev4.guide_bytes(work/"index"/dev4.GUIDE)
        if dev4.CORNER in manifests[0]:
            changes[dev4.PLUGIN]=dev4.corner_bytes(work/"index"/dev4.PLUGIN)
            require(manifests[0][dev4.STRENGTH]==dev4.STRENGTH_SOURCE,
                    "Different candidate sizing policy")
        elif dev4.STRENGTH in manifests[0]:
            require(manifests[0][dev4.STRENGTH]==dev4.STRENGTH_DEV4,"Different strength search")
            changes[dev4.STRENGTH]=dev4.strength_bytes(work/"index"/dev4.STRENGTH)
    files = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", revision, "--", "src", "verif/layout",
         "librelane_plugin_mimic.py", "librelane_plugin_route.py", "librelane_plugin_sram_pdn.py",
         "odb_stripes.py", "flow/trim_macro_lef.py", "flow/check_power_grid.tcl", "info.yaml"],
        cwd=work/"index", text=True).splitlines()
    require("src/mimic_store.v" in files and changes.keys() <= set(files), "Incomplete design")
    for name in files + ["src/config_merged.json"]:
        if name in changes:
            expected = changes[name]
        elif name in files:
            expected = (work/"index"/name).read_bytes()
        else:
            expected = (work/"evidence/config_merged.json").read_bytes()
        require((base/"chip"/name).read_bytes() == (work/"chip"/name).read_bytes() == expected, name)


def prepare(base, work, threshold=.330, reset_threshold=.400):
    """Reuse the initial route's own STA reports and exactly seven views."""
    original = base/"chip"
    next_chip = work/"chip"
    run = original/"runs/wokwi"
    sta, = run.glob("*-openroad-stapostpnr")
    record = load(base/"evidence/verified.json")
    identity = index(work/"index")
    require(identity == index(base/"index"), "Different source trees")
    revision, src = identity
    require(src == record["source"], "Different archived source")
    for name in ("source.sha256", "stage.txt", "variant.txt", "config_merged.json"):
        require((base/"evidence"/name).read_bytes() == (work/"evidence"/name).read_bytes(), name)
    require(not (next_chip/"runs").exists() and not (next_chip/"inputs").exists(), "Use a new destination")
    config = load(original/"src/config_merged.json")
    resolved = load(run/"resolved.json")
    for key in ("PL_TARGET_DENSITY_PCT", "CLOCK_PERIOD", "DESIGN_NAME",
                "PL_RESIZER_HOLD_SLACK_MARGIN", "GRT_RESIZER_HOLD_SLACK_MARGIN"):
        require(config[key] == resolved[key], f"Changed setting {key}")
    require(config["CLOCK_PERIOD"] == 20.833333, "Clock must be 48 MHz")
    require(config["PL_TARGET_DENSITY_PCT"] == record["requested"], "Different placement")
    require(set(stage.INPUTS) <= record["verified_sha256"].keys(), "Missing original design views")
    sources(base, work, record, revision)
    pins, selection = stage.plan(sta, threshold, reset_threshold, paired=True)
    require(bool(pins), "No delay is justified by this route")
    state = load(sta/"state_out.json")
    require(digest(sta/"state_out.json") == record["corners"]["sta_sha256"], "Different STA report")
    initial = {"metrics": state["metrics"]}
    selection.update(base=revision, src=src, request=record["requested"], inputs_sha256={},
                     report_hashes={str(p.relative_to(sta)): digest(p)
                                    for p in sorted(sta.glob("*/m[ia][nx].rpt"))})
    require(len(selection["report_hashes"]) == 6, "Expected both path reports for three corners")
    for key in stage.INPUTS:
        target = stage.copy_input(run, key, Path(state[key]), next_chip)
        value = digest(target)
        require(value == record["verified_sha256"][key], f"Different {key}")
        selection["inputs_sha256"][key] = value
        initial[key] = str(target.resolve())
    for name in ("librelane_plugin_reserve.py", "reserve.tcl"):
        shutil.copyfile(stage.HERE/name, next_chip/name)
    with (next_chip/"reserve-pins.txt").open("x") as f:
        for pin in sorted(pins):
            print(pin, pins[pin], file=f)
    selection["selection_sha256"] = digest(next_chip/"reserve-pins.txt")
    overlay = stage.overlay(config)
    if toolchain(record) == CURRENT:
        dev4.validate(overlay, resume=True, classify=True)
    for name, obj in {"initial": initial, "reserve": overlay, "selection": selection}.items():
        stage.dump(next_chip/(name+".json"), obj)
    for name in ("selection.json", "reserve.json", "reserve-pins.txt"):
        shutil.copyfile(next_chip/name, work/"evidence"/name)
    # Preserve the original placement separately. The second run begins at routing.
    place, = run.glob("*-openroad-globalplacement")
    evidence = work/"evidence/placement"
    (evidence/place.name).mkdir(parents=True, exist_ok=False)
    shutil.copyfile(run/"resolved.json", evidence/"resolved.json")
    shutil.copyfile(place/"openroad-globalplacement.log", evidence/place.name/"openroad-globalplacement.log")
    shutil.copyfile(base/"evidence/verified.json", evidence/"original.json")
    return selection


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("work", type=Path)
    p.add_argument("--threshold", type=float, default=.330)
    p.add_argument("--reset-threshold", type=float, default=.400)
    args = p.parse_args()
    print(prepare(args.base.resolve(), args.work.resolve(), args.threshold, args.reset_threshold))
