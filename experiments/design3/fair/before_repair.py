# SPDX-License-Identifier: Apache-2.0
"""Compare two existing, fully extracted trials before the repair in step 47."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

import control
from control import require

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
ID = json.loads((LAB / "identity.json").read_bytes())
FAIR = ID["variants"]["fair"]
ATTEMPT = json.loads((LAB / "layout/evidence/fair-40.json").read_bytes())
SLOW, TYP, FAST = "nom_slow_1p08V_125C", "nom_typ_1p20V_25C", "nom_fast_1p32V_m40C"
CORNERS = (SLOW, TYP, FAST)
EARLY = control.RUN_FILES[:-1]
JOB = 156466396784
AREA = "design__instance__area__stdcell"
CELLS = "design__instance__count__stdcell"
SEQUENTIAL = "design__instance__count__class:sequential_cell"
MACRO = "design__instance__area__macros"
SETUP = "timing__setup__ws"
HOLD = "timing__hold__ws"


def digest(data):
    return sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=LAB)


def validate_source(tree, config, hashes):
    require(config["PL_TARGET_DENSITY_PCT"] == 40 and config["CLOCK_PERIOD"] == 20.833333,
            "Different request or clock")
    names = [n.removeprefix("dir::") for n in config["VERILOG_FILES"]] + ["mimic_regs.vh"]
    require(len(set(names)) == len(names) == 12, "Different RTL file list")
    for name in names:
        require(hashes["src/" + name] == digest(git("show", tree + ":" + name)), "Mismatched " + name)


def placement(log):
    target = re.findall(r"Target density ([.\d]+) is too low", log)
    require(target and float(target[0]) == .40, "Missing requested density")
    start = re.findall(r"Placement target density:\s+([.\d]+)", log)
    require(start and float(start[0]) == .46, "Initial placement mismatch")
    return 46


def extract(files, sequential):
    """Do not mix step 46's current typical and stale fast/slow entries."""
    synth, placed, sent, received, trial = [json.loads(files[k]) for k in EARLY]
    require(sent == received, "Unmatched step 46 to 47 transfer")
    stats = sent["metrics"]
    middle = placed["metrics"]
    require(all(s[MACRO] == 79673.7 and s["design__instance__count__macros"] == 1
                for s in (middle, stats, trial)), "Memory changed")
    for s in (stats, trial):
        require(s[SEQUENTIAL] == sequential and s["design__instance__count__class:clock_gate_cell"] == 40,
                "Unexpected sequential count")
        require(s[CELLS] > sequential and s[AREA] > s[MACRO], "Missing area")
    for key in (SETUP, HOLD):
        require(stats[key] == stats[key + "__corner:" + TYP], "Missing typical estimate")
    result = dict(synthesis_cells=synth["metrics"]["design__instance__count"],
                  synthesis_area_um2=synth["metrics"]["design__instance__area"],
                  placed_cells=middle[CELLS], placed_area_um2=middle[AREA],
                  global_cells=stats[CELLS], global_area_um2=stats[AREA],
                  global_typ_setup_ns=stats[SETUP], global_typ_hold_ns=stats[HOLD],
                  trial_cells=trial[CELLS], trial_area_um2=trial[AREA],
                  sequential=trial[SEQUENTIAL], macro_um2=trial[MACRO],
                  wire_um=trial["route__wirelength"], drc=trial["route__drc_errors"],
                  setup_ns=trial[SETUP], hold_ns=trial[HOLD],
                  setup_violations=trial["timing__setup_vio__count"],
                  hold_violations=trial["timing__hold_vio__count"])
    require(trial["timing__unannotated_net_filtered__count"] == 0, "Unexplained unannotated wires")
    labels = {SLOW: "slow", TYP: "typ", FAST: "fast"}
    for key, base in (("setup", SETUP), ("hold", HOLD)):
        ns, errors = [], []
        for corner in CORNERS:
            suffix = "__corner:" + corner
            value = trial[base + suffix]
            error = trial["timing__" + key + "_vio__count" + suffix]
            require(type(error) is int and error >= 0 and (value < 0) == bool(error), "Corner violations")
            result[labels[corner] + "_" + key + "_ns"] = value
            ns.append(value)
            errors.append(error)
        require(min(ns) == result[key + "_ns"] and sum(errors) == result[key + "_violations"],
                "Different aggregate or minimum")
    require(all(type(x) in (int, float) and math.isfinite(x) for x in result.values()), "Nonfinite")
    return result


def read_fair(path):
    require(digest(path.read_bytes()) == ATTEMPT["archive"]["archive_sha256"], "Wrong fair archive")
    require(FAIR["patches"] == ["fair/order.patch"] and FAIR["src"] == ATTEMPT["source"] and
            digest((HERE / "order.patch").read_bytes()) == ID["layers"]["fair/order.patch"],
            "Different selector")
    changed = git("diff", "--name-only", control.SOURCE, FAIR["src"]).decode().splitlines()
    require(changed == ["mimic_regs.vh", "mimic_store.v"], "Unrelated hardware change")
    with ZipFile(path) as z:
        def read(name):
            return z.read("evidence/" + name)
        require(read("variant.txt").strip() == b"fair" and read("exit.code").strip() == b"1",
                "Wrong or completed run")
        cfg = json.loads(read("config_merged.json"))
        initial = placement(read("flow.log").decode())
        hashes = {name: sha for sha, name in
                  (line.split() for line in read("source.sha256").decode().splitlines())}
        validate_source(FAIR["src"], cfg, hashes)
        files = {k: read(k) for k in EARLY}
    return cfg, dict(src=FAIR["src"], requested=40, initial=initial, archive=ATTEMPT["archive"],
                     hashes={k: digest(v) for k, v in files.items()}, measurements=extract(files, 5535))


def read_control(folder, cfg):
    manifest = json.loads((folder / "control.json").read_bytes())
    require(manifest["commit"] == control.COMMIT and manifest["run"] == control.RUN and
            manifest["artifact"] == control.ARTIFACT and manifest["checksum"] == control.CHECKSUM and
            manifest["src"] == control.SOURCE == ID["parent_src"], "Wrong control")
    hashes = manifest["digests"]
    for path in folder.rglob("*"):
        if path.is_file() and path.name != "control.json":
            require(hashes[path.relative_to(folder).as_posix()] == digest(path.read_bytes()),
                    "Modified report " + path.name)
    control_cfg = json.loads((folder / "src/config_merged.json").read_bytes())
    require(cfg == control_cfg, "Different merged settings")
    validate_source(control.SOURCE, control_cfg, hashes)
    lines = (HERE / "evidence/control46.log.txt").read_text()
    require("SHA256 digest of uploaded artifact is " + control.CHECKSUM in lines, "Unlinked log")
    initial = placement(lines)
    files = {k: (folder / k).read_bytes() for k in EARLY}
    final = json.loads((folder / "final/metrics.json").read_bytes())
    baseline = json.loads(git("show", "773f7fb7de14f41ede6586c1e976e08766734a80:experiments/design2/results/routed-40.json"))
    require(baseline["src"] == control.SOURCE and baseline["initial"] == initial and
            all(baseline[k] == final[key] for k, key in (("cells", CELLS), ("area_um2", AREA),
                ("setup_ns", SETUP), ("hold_ns", HOLD), ("wire_um", "route__wirelength"))),
            "Different control route")
    return dict(src=control.SOURCE, requested=40, initial=initial, run=control.RUN, job=JOB,
                artifact=control.ARTIFACT, archive_sha256=control.CHECKSUM,
                hashes={k: digest(v) for k, v in files.items()}, measurements=extract(files, 5534))


def compare(fair_zip, folder):
    cfg, trial = read_fair(fair_zip)
    if not folder:
        return trial
    ref = read_control(folder, cfg)
    require(trial["initial"] == ref["initial"] and trial["hashes"][EARLY[-1]] != ref["hashes"][EARLY[-1]],
            "Unpaired trials")
    delta = {key: value - ref["measurements"][key] for key, value in trial["measurements"].items()}
    return dict(scope="before repair at step 47, not a final layout", candidate_A=ref, fair=trial,
                fair_minus_candidate_A=delta)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("fair_reports", type=Path)
    p.add_argument("control", nargs="?", type=Path)
    options = p.parse_args()
    print(json.dumps(compare(options.fair_reports, options.control), indent=2))
