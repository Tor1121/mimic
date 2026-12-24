# SPDX-License-Identifier: Apache-2.0
"""Bind a single raw local route to the staged E2 sources, checks and final views."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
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
import restore
import footprints
import clock_rule
from latches import synthesis


def source(work):
    meta, chip = work / "evidence", work / "chip"
    spec = load(HERE / "identity.json")
    require(load(meta / "identity.json") == spec, "Unexpected source identity")
    api = load(HERE / "guide_api.json")
    require(load(meta / "guide_api.json") == api and api["parent"] == spec["layers"][-1][2],
            "Unexpected guide adapter")
    guide = api["layer"][2]
    timing = load(HERE / "sta_api.json")
    require(load(meta / "sta_api.json") == timing and timing["parent"] == guide, "Unexpected timing reader")
    reader = timing["layer"][2]
    leaf = load(HERE / "leaf.json")
    require(load(meta / "leaf.json") == leaf and leaf["parent"] == reader, "Unexpected clock repair")
    tree = leaf["layer"][2]
    for name, sha, _ in (*spec["layers"], api["layer"], timing["layer"], leaf["layer"]):
        require(digest(HERE / name) == sha, name)
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=HERE)
    script = "verif/layout/obstacle.py"
    old = git("show", api["parent"] + ":" + script)
    require(git("diff", "--name-only", api["parent"], guide).decode().splitlines() == [script] and
            old.count(b"block.getDb()") == 1 and
            old.replace(b"block.getDb()", b"block.getDataBase()") == git("show", guide + ":" + script),
            "Guide adapter must change only the database accessor")
    require(git("diff", "--name-only", guide, reader).decode().splitlines() == ["verif/layout/strength.py"],
            "Timing reader changed other inputs")
    require(git("rev-parse", reader + ":src").decode().strip() == spec["src"], "Wrong circuit")
    require(git("rev-parse", tree + ":src").decode().strip() == leaf["src"] and
            git("diff", "--name-only", reader, tree).decode().splitlines() ==
            ["src/mimic_repair.tcl", "verif/layout/repair.py"] and
            git("diff", "--name-only", spec["src"], leaf["src"]).decode().splitlines() ==
            ["mimic_repair.tcl"], "Clock repair must preserve all RTL and settings")
    if (meta / "dev4.json").exists():
        from stage import verify_dev4
        current = load(HERE / "dev4.json")
        require(load(meta / "dev4.json") == current and current["parent"] == tree, "Dev4 parent")
        name, sha, latest = current["layer"]
        require(digest(HERE / name) == sha and
                git("diff", "--name-only", tree, latest).decode().splitlines() ==
                ["src/librelane_plugin_mimic_repair.py", "verif/layout/corner.tcl", script,
                 "verif/layout/strength.py", "verif/layout/test_corner.py"], "Unexpected dev4 change")
        require(git("rev-parse", latest + ":src").decode().strip() == current["src"] and
                old.replace(b"block.getDb().getTech()", b"block.getTech()") == git("show", latest + ":" + script),
                "Different dev4 guide")
        verify_dev4(chip, current)
        tree = latest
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
    clock_rule.inputs(meta)
    if (meta / "selection.json").exists():
        from hold_pass import check_inputs
        check_inputs(work)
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
    for key in ("gds", "lef", "def", "nl", *restore.DATABASE):
        path, = (run / "final" / key).iterdir()
        actual = digest(path)
        require(actual == hashes[path.relative_to(run).as_posix()], "Changed " + key)
        if key not in ("gds", "lef"):
            require(actual == timed[key], "Timing view mismatch for " + key)
        files[key] = actual
    # Trace all seven timed inputs through every surviving step and
    # independently re-hash the original paths before any archiving.
    held = (meta / "selection.json").is_file()
    selection = load(meta / "selection.json") if held else None
    restore.track(run, files, selection, version=dev4.VERSION)
    sta, = run.glob("*-openroad-stapostpnr/state_out.json")
    state = load(sta)
    for key in ("def", "nl", *restore.DATABASE):
        require(digest(Path(state[key])) == files[key], "Original timing input " + key)
    detail = load(meta / "corners.json")
    require(detail == corners.extract(run) and detail["sta_sha256"] == digest(sta), "Different STA")
    config = load(run / "resolved.json")
    src = source(work)
    leaf = load(HERE / ("dev4.json" if (meta / "dev4.json").exists() else "leaf.json"))
    # Include the original field names consumed by the frozen delay selector.
    measured = load(meta / "measure.json")
    require(measured["request"] == config["PL_TARGET_DENSITY_PCT"] == measured["initial"], "Placement")
    return dict(src=src, source=leaf["src"], staged_tree=leaf["layer"][2], variant="e2-dual", verified_sha256=files,
                initial=measured["initial"],
                reported_views=files,
                synth_sha256=digest(synthesis(work / "chip")),
                requested=config["PL_TARGET_DENSITY_PCT"], clock_ns=config["CLOCK_PERIOD"],
                reported_checks=status, toolchain=dev4.identify(), power=load(meta / "power.json"),
                corners=detail, clock_rule=clock_rule.settings(work),
                path_skew=clock_rule.post_route(run, corners.CORNERS),
                initial_global_route=clock_rule.global_route(work))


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
    """Also run both original dev4 readers on the live steps and extraction inputs."""
    ref = load(HERE / "identity.json")["source_commit"]
    readers = {
        "overlaps.py": "a834633a60a01fd207b59f116ce8551cd0a8417d18d2dfadfe66a3d6a8a92c95",
        "verify.py": "a34fe9aa39bb931e96d1fbcd2314608815c653cef6be7c740ca7c70200b7e362",
    }
    with TemporaryDirectory() as temp:
        for name, expected in readers.items():
            data = subprocess.check_output(["git", "show", ref + ":experiments/two_crc/dev4/" + name], cwd=HERE)
            require(hashlib.sha256(data).hexdigest() == expected, "Different dev4 reader " + name)
            (Path(temp) / name).write_bytes(data)
        result = json.loads(subprocess.check_output([sys.executable, "-B", Path(temp) / "verify.py", chip.parent]))
    require(result["librelane"] == dev4.VERSION and result["pdk"] == dev4.identify()["pdk"] and
            result["lef"] == power["raw_lef"] and result["held"] == power["resumed"] and
            result["odb"] == power["grid"]["odb_sha256"], "Different dev4 physical inputs")
    record = result["overlaps"]
    checked = power["overlap_review"]
    for key in ("entries", "stretches", "def_sha256", "map_sha256", "feedback_sha256"):
        require(checked[key] == record[key], "Feedback mismatch for " + key)
    require(record["extraction_sha256"] == power["step_sha256"]["magic-spiceextraction"],
            "Different extraction step")
    return dict(**record, reader_sha256=readers)


def check_stream(work, verified):
    """Check the actual GDS hierarchy, stripe polygons and macro against the kit."""
    run = work / "chip/runs/wokwi"
    meta = work / "evidence"
    extract, = run.glob("*-magic-spiceextraction")
    script = HERE.parent / "design3/layout/feedback_cases/stream.py"
    pdk = load(meta / "kit.json")["root"]
    python = os.environ.get("E2_GEOMETRY_PYTHON", sys.executable)
    with TemporaryDirectory() as td:
        report = Path(td) / "stream.json"
        output = subprocess.check_output([python, "-B", script, pdk, run / "final", extract,
                                          meta / "verified.json", report])
        record = load(report)
        require(json.loads(output) == record, "Stream report changed")
    require(record["gds"] == verified["verified_sha256"]["gds"] and
            record["extraction"] == verified["power"]["overlap_review"], "Stream input mismatch")
    require(record["metal4_shapes"] == 56 and record["stripes"] == 22, "Missing geometry")
    if record["extraction"]["entries"]:
        require(record["clearance_nm"] > 0, "Marker touches memory metal")
    return record


def review(work):
    chip = work / "chip"
    meta = work / "evidence"
    verified = views(work)
    require(verified == load(meta / "verified.json"), "Changed after review")
    report = meta / "physical"
    run = chip / "runs/wokwi"
    held = (meta / "selection.json").is_file()
    row = metrics.measurements(run, placement_run=meta / "placement" if held else None)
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
    floorplan, _ = footprints.read(next((run / "final/def").glob("*.def")),
                                   next((run / "final/nl").glob("*.nl.v")),
                                   Path(load(meta / "kit.json")["root"]) / dev4.PDK, dev4.LEF)
    require(all(floorplan["sha256"][k] == hashes[k] for k in ("def", "nl")), "Placement views")
    require(floorplan["sha256"]["macro"] == digest(Path(power["raw_lef"])), "Different footprint LEF")
    require(floorplan["sha256"]["library"] ==
            "c47c436758ae87288324aa1f5a84fcc8faf813bf19df1a400b32258fff4e1219", "Cell LEF")
    extraction = check_extraction(chip, power)
    stream = check_stream(work, verified)
    top = load(chip / "runs/wokwi/resolved.json")["DESIGN_NAME"]
    for kind, suffix in (("gds", "gds"), ("lef", "lef"), ("nl", "v")):
        require(digest(chip / "submission" / f"{top}.{suffix}") == hashes[kind], "Precheck " + kind)
    require(digest(chip / "submission/info.yaml") == digest(chip / "info.yaml"), "Precheck manifest")
    xml = meta / "precheck/results.xml"
    require(digest(xml) == digest(chip / "tt/precheck/reports/results.xml"), "Changed precheck")
    names = prechecks.check(xml)
    require(names == load(meta / "precheck/names.json"), "Precheck names")
    extra = {}
    if held:
        from hold_pass import check_final
        extra["hold_pass"] = check_final(work)
    return dict(**verified, **validate(row), metrics=row, prechecks=names, results_sha256=digest(xml),
                rules=rules_record, extraction=extraction, stream=stream, footprints=floorplan,
                latch_check=digest(report / "latches.log"), **extra)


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
