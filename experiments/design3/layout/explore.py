# SPDX-License-Identifier: Apache-2.0
"""Recompute exploratory figures from a route's report ZIP. Never issue a qualification."""

import argparse
from datetime import datetime
import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from restore import HERE, IMAGE, corners, digest, load, one, require
from metrics import measurements

HEX = r"[0-9a-f]{64}"


def inspect_reports(folder):
    label = (folder / "variant.txt").read_text().strip() if (folder / "variant.txt").is_file() else "b1"
    identity = load(HERE.parent / "identity.json")
    source = identity if label == "b1" else identity["variants"][label]
    expect = [identity["parent"], identity["parent_src"], source["tree"], source["src"]]
    hashes = [line.split()[-1] for line in (folder / "stage.txt").read_text().splitlines()]
    require(hashes == expect, "Unknown stage")
    image = (folder / "image.txt").read_text().strip()
    current = (folder / "toolchain.json").exists()
    if current:
        import dev4
        version = load(folder/"toolchain.json")
        require(version == dev4.identify() and image == version["image"], "Unknown toolchain")
        dev4.validate(load(folder/"config_merged.json"), classify=True)
        if (folder/"resolved.json").exists():
            resolved = load(folder/"resolved.json")
            dev4.validate(resolved, resolved=True, resume=(folder/"selection.json").exists(),
                          classify=True)
    else:
        require(image == IMAGE, "Unknown image")
    config = load(folder / "config_merged.json")
    require(config["CLOCK_PERIOD"] == 20.833333, "Wrong period")
    start = datetime.fromisoformat((folder / "start").read_text().strip())
    # Cancellation may stop the shell itself. A later artifact upload can
    # preserve extracted timing without ever recording an exit or end time.
    finished = all((folder / key).is_file() for key in ("end", "exit.code"))
    if finished:
        end = datetime.fromisoformat((folder / "end").read_text().strip())
        require(end >= start, "End before start")
    result = dict(variant=label, source=source["src"], staged_tree=source["tree"],
                  requested=config["PL_TARGET_DENSITY_PCT"], clock_ns=config["CLOCK_PERIOD"],
                  stage_seconds=int((end - start).total_seconds()) if finished else None,
                  tool_exit=int((folder / "exit.code").read_text().strip()) if finished else None,
                  reported_checks=load(folder / "collection.json"),
                  last_step=sorted(path.name for path in folder.glob("[0-9]*-*") if path.is_dir())[-1])
    result["phase"] = "incomplete"
    if current:
        result["toolchain"] = version
    if not finished:
        result["interrupted"] = True
    # An interrupted route can still have a valid post-route STA report.
    # Never substitute mid-route STA or early estimates for missing signoff.
    routed = list(folder.glob("*-openroad-stapostpnr/state_out.json"))
    if not routed:
        early = sorted(folder.glob("*-openroad-stamidpnr*/state_out.json"))
        if early:
            metrics = load(early[-1])["metrics"]
            fields = ("design__instance__count__stdcell", "design__instance__area__stdcell",
                      "design__instance__area__macros",
                      "timing__setup__ws__corner:" + corners.TYP,
                      "timing__hold__ws__corner:" + corners.TYP)
            result["intermediate_only"] = {key: metrics[key] for key in fields if key in metrics}
        return result
    sta, = routed
    metrics = load(sta)["metrics"]
    result["phase"] = "post-route"
    result["sta_sha256"] = digest(sta)
    details = {}
    for corner in corners.CORNERS:
        keys = {**corners.COUNTERS, "setup_ns": "timing__setup__ws", "hold_ns": "timing__hold__ws"}
        row = {key: metrics[name + "__corner:" + corner] for key, name in keys.items()}
        require(all(math.isfinite(v) for v in row.values()), "Invalid corner metric")
        details[corner] = row
    result["corners"] = details
    result["minima_ns"] = {key: min(case[key + "_ns"] for case in details.values()) for key in ("setup", "hold")}
    if not finished:
        # Preserve only observations actually present in the timing step.
        keys = ("design__instance__count__stdcell", "design__instance__area__stdcell",
                "design__instance__area__macros", "route__wirelength")
        result["sta_only"] = {k: metrics[k] for k in keys if k in metrics}
        return result
    if not all(p.is_file() and p.stat().st_size for p in (folder / "measure.json", folder / "corners.json")):
        require(result["tool_exit"] or any(result["reported_checks"].values()), "Missing final reports")
        return result
    delayed = (folder / "selection.json").exists()
    measured = measurements(folder, placement_run=folder / "placement" if delayed else None)
    reported = load(folder / "measure.json")
    require(measured == {k: v for k, v in reported.items() if k not in ("nl_sha256", "def_sha256")},
            "Measurements disagree with report")
    require(reported["request"] == result["requested"], "Wrong request")
    old = load(folder / "corners.json")
    require(all(old[k] == v for k, v in details.items()) and old["sta_sha256"] == result["sta_sha256"],
            "Corner details disagree with STA")
    result["unused_clock_outputs"] = old["unused_clock_outputs"]
    result["metrics"] = reported
    saved = load(folder / "final-hashes.json")
    result["manifest_sha256"] = digest(folder / "final-hashes.json")
    for name in ("nl", "def", "gds", "odb", "sdc", "spef"):
        sha, = [v for k, v in saved.items() if k.startswith(f"final/{name}/")]
        require(re.fullmatch(HEX, sha), "Bad digest")
        result.setdefault("reported_views", {})[name] = sha
    require(reported["def_sha256"] == result["reported_views"]["def"]
            and old["nl_sha256"] == reported["nl_sha256"] == result["reported_views"]["nl"],
            "Unmatched layout or netlist digest")
    if current and not result["reported_checks"].get("power", 1):
        import macro_feedback
        power = load(folder/"power.json")
        review = power["overlap_review"]
        extracted, = folder.glob("[0-9]*-magic-spiceextraction")
        count = reported[macro_feedback.METRIC]
        require(power["toolchain"] == version and power["illegal_overlaps"] == count and
                power["feedback_sha256"] == digest(extracted/"feedback.txt") and
                result["reported_checks"].get("overlaps") == 0 and
                review["log_sha256"] == digest(folder/"overlaps.log"),
                "Incomplete layout overlap review")
        macro_feedback.bind(review, count, reported["def_sha256"], power["feedback_sha256"])
        result["power"] = power
    return result


def read_zip(path, record):
    require(digest(path) == record["archive_sha256"], "Wrong archive")
    with TemporaryDirectory() as temp, ZipFile(path) as z:
        files = z.namelist()
        require(len(files) == len(set(files)) and
                all(not Path(name).is_absolute() and ".." not in Path(name).parts for name in files),
                "Unsafe or repeated entry")
        z.extractall(temp)
        return {"archive": record, **inspect_reports(one(Path(temp), "stage.txt").parent)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path)
    parser.add_argument("record", type=Path, help="Metadata JSON or previously generated receipt")
    args = parser.parse_args()
    meta = load(args.record)
    receipt = read_zip(args.reports, meta.get("archive", meta))
    if "archive" in meta:
        require(receipt == meta, "Receipt does not reproduce")
    print(json.dumps(receipt, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
