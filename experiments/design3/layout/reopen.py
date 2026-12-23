# SPDX-License-Identifier: Apache-2.0
"""Reopen ordinary dev4 placements one at a time, without launching a layout."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import change
import dev4
import explore
import hold_paths
from restore import HERE, digest, load, one, require

sys.path.insert(0, str(HERE.parent / "checks"))
import archives  # noqa: E402

PARTS = {"reports", "paths", "physical", "database"}


def staging_tree(work):
    # stage.py registers a detached worktree. Keep that registration inside
    # the temporary directory, even on a failed read. Never prune the caller's
    # other worktrees. A shared clone only reads the original object store.
    source = HERE.parents[2]
    clone = work/"source"
    subprocess.run(["git", "clone", "--quiet", "--shared", "--no-tags", "--no-checkout",
                    source, clone], check=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
    subprocess.run(["git", "checkout", "--quiet", "--detach", commit], cwd=clone, check=True)
    layout = clone/HERE.relative_to(source)
    for key in (dev4.PLUGIN,*dev4.CORNER_FILES):
        require(digest(source/key)==digest(clone/key),"The restoration needs committed "+key)
    for name in ("../stage.py", "../identity.json", "unpack.sh", "build.sh", "toolchain.sh",
                 "restore.py", "dev4.py", "metrics.py", "foundry.py", "foundry.tcl",
                 "macro_feedback.py", "power.py", "grid.py", "grt_profile.py", "strength_setup.py",
                 *dev4.GROUP_FILES.values()):
        require(digest(HERE/name) == digest(layout/name),
                "The inner restoration needs the committed " + name)
    return layout


def inputs(rows):
    """One source revision, run and ordinary route for all four ZIPs."""
    named = archives.validate(rows)
    require(len({r["run"] for r in rows}) == 1, "Different placement runs")
    prefix = rows[0]["name"].rsplit("-", 1)[0]
    match = re.fullmatch(r"d3-(b2|c2|e1)-([0-9]{2})", prefix)
    require(match and 35 <= int(match[2]) <= 65, "Expected an ordinary placement")
    require(set(named) == {prefix+"-"+s for s in PARTS} and
            all(key == row["name"] for key, row in named.items()), "Unrelated placement archives")
    row = named[prefix+"-reports"]
    reference = dict(run=row["run"], head=row["head"], artifact=row["id"],
                     name=row["name"], archive_sha256=row["sha256"])
    return prefix, match[1], int(match[2]), reference


def bind(route, doc, variant, density):
    """Cross-check the independent ZIP reader against the restored inputs and final views."""
    require(doc["variant"] == route["variant"] == variant and
            doc["requested"] == route["requested"] == density, "Different route")
    require(route["phase"] == "post-route" and route["tool_exit"] == doc["librelane_status"] == 0,
            "Incomplete flow")
    require(doc["toolchain"] == route["toolchain"] == dev4.identify(), "Different dev4 profile")
    for k in ("source", "staged_tree", "clock_ns", "power", "reported_checks"):
        require(doc[k] == route[k], "Different " + k)
    require(doc["timing"] == route["metrics"] and doc["corners"]["sta_sha256"] == route["sta_sha256"],
            "Different STA or final metrics")
    require(set(route["corners"]) == set(change.CORNER) and
            all(doc["corners"][key] == route["corners"][key] for key in change.CORNER),
            "Different corners")
    for kind in ("nl", "def", "gds", "odb", "sdc"):
        require(doc["verified_sha256"][kind] == route["reported_views"][kind], "Different " + kind)


def reopen(manifest, tools, pdk, cache, fetch, scratch):
    rows = load(manifest)
    prefix, variant, density, ref = inputs(rows)
    with TemporaryDirectory(dir=scratch) as folder:
        work = Path(folder).resolve()
        unpacked = work/"archives"
        archives.restore(rows, unpacked, [], cache, fetch)
        reports = one(unpacked/(prefix+"-reports"), "stage.txt").parent
        route = dict(archive=ref, **explore.inspect_reports(reports))
        record = HERE/"evidence"/f"{variant}-{density}.json"
        require(load(record) == route, "Placement notebook does not reproduce")
        trial = work/"trial"
        # The logic argument selects only the view restoration. No verification
        # suite or layout is run by unpack.sh. Its build uses PREPARE_ONLY=1.
        layout = staging_tree(work)
        subprocess.run(["bash", layout/"unpack.sh", variant, str(density), "logic", tools.resolve(),
                        unpacked/prefix], cwd=work, check=True, stdout=sys.stderr)
        path = trial/"evidence/verified.json"
        doc = load(path)
        bind(route, doc, variant, density)
        summary = change.read(trial)
        require(summary["receipt_sha256"] == digest(path), "Changed verification record")
        paths = hold_paths.run(route, unpacked/(prefix+"-paths"))
        physical = unpacked/(prefix+"-physical")
        extraction, = (trial/"chip/runs/wokwi").glob("*-magic-spiceextraction")
        metal = work/"metal.json"
        subprocess.run([sys.executable, "-B", HERE/"feedback_cases/stream.py", pdk.resolve(),
                        physical, extraction, record, metal], check=True, stdout=sys.stderr)
        gds = load(metal)
        require(gds["extraction"] == route["power"]["overlap_review"] and
                gds["gds"] == summary["views"]["gds"], "Different GDS or feedback")
        return dict(name=prefix, manifest_sha256=digest(manifest), record_sha256=digest(record),
                    placement=summary, paths=paths, metal=gds)


def report(manifests, **options):
    require(1 <= len(manifests) <= 2, "Expected one placement or one matched pair")
    records = [reopen(path, **options) for path in manifests]
    result = dict(scope="ordinary dev4 placements before hold repair, no qualification", routes=records)
    if len(records) == 2:
        pair = change.compare(*(r["placement"] for r in records))
        result["comparison"] = {k: v for k, v in pair.items() if k not in ("before", "after")}
    return result


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("tools", type=Path, help="Pinned support checkout")
    p.add_argument("pdk", type=Path, help="Parent of ihp-sg13cmos5l")
    p.add_argument("manifests", type=Path, nargs="+", help="One archive list, or two in change order")
    p.add_argument("--cache", type=Path, default=Path.cwd(), help="Directory of original ZIPs")
    p.add_argument("--fetch", action="store_true", help="Fetch missing ZIPs by ID with gh")
    p.add_argument("--scratch", type=Path, help="Parent for temporary extraction")
    args = p.parse_args()
    print(json.dumps(report(**vars(args)), indent=2, allow_nan=False, sort_keys=True))
