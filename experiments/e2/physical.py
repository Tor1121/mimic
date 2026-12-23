# SPDX-License-Identifier: Apache-2.0
"""Bind a single raw local route to the staged E2 sources, checks and final views."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "design3/layout"))
import dev4
import grid
import prechecks
from assess import minimum_slacks
from dev4 import digest, load, require
from reserve.decision import FAST, TYP, SLOW
from reserve import completion
import corners
import metrics


def source(work):
    meta, chip = work / "evidence", work / "chip"
    spec = load(HERE / "identity.json")
    require(load(meta / "identity.json") == spec, "Unexpected source identity")
    tree = spec["layers"][1][2]
    for name, sha, _ in spec["layers"]:
        require(digest(HERE / name) == sha, name)
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=HERE)
    require(git("rev-parse", tree + ":src").decode().strip() == spec["src"], "Wrong RTL")
    paths = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", tree, "src",
                                     "verif/layout", "verif/netlist", "info.yaml"],
                                    cwd=HERE.parents[1], text=True).splitlines()
    require("src/mimic_crc.v" in paths and "verif/layout/obstacle.py" in paths, "Missing sources")
    for path in paths:
        if path == "src/config.json":
            continue  # the pinned adapter checks the generated configuration
        require(git("show", tree + ":" + path) == (chip / path).read_bytes(), path)
    subprocess.run(["sha256sum", "-c", "--quiet", meta / "source.sha256"], cwd=chip, check=True)
    require((chip / "src/config_merged.json").read_bytes() == (meta / "config_merged.json").read_bytes(),
            "Different build configuration")
    require(load(meta / "flow-inputs.json") == dev4.fingerprint(chip), "Modified flow")
    return spec["src"]


def views(work):
    run = work / "chip/runs/wokwi"
    meta = work / "evidence"
    require((meta / "exit.code").read_text().strip() == "0", "Incomplete run")
    required = {"measure", "corners", "completion", "latches", "power", "supply", "macro_drc", "overlaps"}
    status = load(meta / "collection.json")
    require(required <= status.keys() and all(v == 0 for v in status.values()), "Unfinished collection")
    dev4.verify(work, require_feedback=True)
    hashes = load(meta / "final-hashes.json")
    timed = load(meta / "timed-hashes.json")
    current = {p.relative_to(run).as_posix(): digest(p)
               for p in (run / "final").rglob("*") if p.is_file()}
    require(current == hashes, "Changed final view inventory")
    require(grid.check(run, run.parent / "grid") == load(meta / "grid.json"), "Grid recheck")
    kit = load(meta / "kit.json")
    require(dev4.kit(Path(kit["root"])) == kit, "Modified kit")
    files = {}
    for key in ("gds", "lef", "def", "nl", "odb", "sdc"):
        path, = (run / "final" / key).iterdir()
        actual = digest(path)
        require(actual == hashes[path.relative_to(run).as_posix()], "Changed " + key)
        if key not in ("gds", "lef"):
            require(actual == timed[key], "Timing view mismatch for " + key)
        files[key] = actual
    return dict(src=source(work), verified_sha256=files)


def validate(row):
    for key in ("drc", "open", "antenna", "antenna_pins", "slew", "cap", "fanout", "setup_fail",
                "hold_fail", "grid", "design__lvs_error__count"):
        require(row[key] == 0, key)
    require(row["disconnected"] == 1, "Unexpected disconnected pin count")
    for rail in ("VPWR", "VGND"):
        require(row[rail + "_connected"] and 0 <= row[rail + "_mV"] < math.inf, rail)
    for corner in (FAST, TYP, SLOW):
        for key in ("setup", "hold", "cap", "slew", "fanout", "unexplained"):
            require(row["corners"][corner][key] == 0, corner + " " + key)
    require(row["setup_ns"] == row["corners"][SLOW]["setup_ns"] and
            row["hold_ns"] == row["corners"][FAST]["hold_ns"], "Corner mismatch")
    require(row["request"] == row["initial"] and 0 < row["initial"] <= 100, "Wrong initial density")
    for key in ("area_um2", "macro_um2", "cells", "wire_um"):
        require(0 < row[key] < math.inf, "Bad physical value " + key)
    setup, hold = minimum_slacks(row)
    return dict(min_setup_ns=setup, min_hold_ns=hold,
                margin="below floor" if setup < .50 or hold < .15 else
                       "preferred" if hold >= .30 else "floor")


def reread(chip, report):
    """Run the original geometry commands again on the surviving raw files."""
    run = chip / "runs/wokwi"
    netlist, = (run / "final/nl").glob("*.nl.v")
    design, = (run / "final/def").glob("*.def")
    feedback, = run.glob("*-magic-spiceextraction/feedback.txt")
    source_map, = (chip / "verif/layout").glob("*.supply.json")
    supply = Path("verif/layout/macro_supply.py")
    pdk = Path(load(run / "resolved.json")["PDK_ROOT"]) / dev4.PDK
    checks = {
        "latches": [HERE / "latches.py", chip, netlist],
        "map": [supply, "map", "--verify", pdk / dev4.LEF, pdk / dev4.GDS, source_map.relative_to(chip)],
        "supply": [supply, "check", design, source_map.relative_to(chip)],
        "overlaps": [supply, "overlaps", design, feedback, source_map.relative_to(chip)],
        "boxes": [supply, "drc", design, report / "drc.magic.rpt", source_map.relative_to(chip)],
    }
    for name, args in checks.items():
        raw = subprocess.check_output([sys.executable, "-B", *args], cwd=chip)
        require(raw and raw == (report / (name + ".log")).read_bytes(), "Different " + name)
    require(digest(feedback) == digest(report / "feedback.txt"), "Archived feedback changed")


def check_extraction(chip, power):
    """Also run the original dev4 reader on the live extraction inputs."""
    ref = load(HERE / "identity.json")["source_commit"]
    data = subprocess.check_output(["git", "show", ref + ":experiments/two_crc/dev4/overlaps.py"],
                                   cwd=HERE)
    expected = "a834633a60a01fd207b59f116ce8551cd0a8417d18d2dfadfe66a3d6a8a92c95"
    require(hashlib.sha256(data).hexdigest() == expected, "Different dev4 feedback reader")
    with TemporaryDirectory() as temp:
        path = Path(temp) / "overlaps.py"
        path.write_bytes(data)
        record = runpy.run_path(str(path))["inspect"](chip, chip / "runs/wokwi")
    checked = power["overlap_review"]
    for key in ("entries", "stretches", "def_sha256", "map_sha256", "feedback_sha256"):
        require(checked[key] == record[key], "Feedback mismatch for " + key)
    require(record["extraction_sha256"] == power["step_sha256"]["magic-spiceextraction"],
            "Different extraction step")
    return dict(**record, reader_sha256=expected)


def review(work):
    chip = work / "chip"
    meta = work / "evidence"
    verified = views(work)
    require(verified == load(meta / "verified.json"), "Changed after review")
    report = meta / "physical"
    run = chip / "runs/wokwi"
    row = metrics.measurements(run)
    require(row == load(meta / "measure.json"), "Measurements changed")
    row["corners"] = corners.extract(run)
    require(row["corners"] == load(meta / "corners.json"), "Timing changed")
    magic = completion.inspect(run)
    require(magic == load(meta / "completion.json"), "DRC completion changed")
    reread(chip, report)
    hashes = verified["verified_sha256"]
    require(row["nl_sha256"] == row["corners"]["nl_sha256"] == hashes["nl"] and
            row["def_sha256"] == hashes["def"], "Different final netlist or DEF")
    rules_record = load(report / "rules.json")
    require(all(rules_record[k] == v for k, v in magic.items()) and
            digest(report / "drc.magic.rpt") == magic["report_sha256"] and
            digest(report / "magic-drc.log") == magic["log_sha256"], "DRC report mismatch")
    require(rules_record["boxes"] == row["magic__drc_error__count"] and
            rules_record["gds_sha256"] == hashes["gds"] and
            rules_record["def_sha256"] == hashes["def"], "Different physical reports")
    require(" inside a macro's outline, 0 outside" in (report / "boxes.log").read_text(), "DRC outside")
    require(": 22 supply stripes on its columns," in (report / "supply.log").read_text(), "Stripes")
    require(digest(report / "overlaps.log") == digest(meta / "overlaps.log"), "Changed feedback")
    power = load(meta / "power.json")
    require(row["magic__illegal_overlap__count"] == power["illegal_overlaps"], "Raw count")
    extraction = check_extraction(chip, power)
    top = load(chip / "runs/wokwi/resolved.json")["DESIGN_NAME"]
    for kind, suffix in (("gds", "gds"), ("lef", "lef"), ("nl", "v")):
        require(digest(chip / "submission" / f"{top}.{suffix}") == hashes[kind], "Precheck " + kind)
    require(digest(chip / "submission/info.yaml") == digest(chip / "info.yaml"), "Precheck manifest")
    xml = meta / "precheck/results.xml"
    require(digest(xml) == digest(chip / "tt/precheck/reports/results.xml"), "Changed precheck")
    names = prechecks.check(xml)
    require(names == load(meta / "precheck/names.json"), "Precheck names")
    return dict(**verified, **validate(row), metrics=row, prechecks=names, results_sha256=digest(xml),
                power=power, rules=rules_record, extraction=extraction, latch_check=digest(report / "latches.log"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("action", choices=("source", "views", "review"))
    args = p.parse_args()
    work = args.work.resolve()
    if args.action == "source":
        print(source(work))
    else:
        record = views(work) if args.action == "views" else review(work)
        print(json.dumps(record, indent=2, allow_nan=False))
