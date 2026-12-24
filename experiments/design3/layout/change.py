# SPDX-License-Identifier: Apache-2.0
"""Measure one hardware change on matched, ordinary dev4 placements."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess

from assess import IDENTITY, SLOW, TYP, FAST
from dev4 import digest, identify, load, require, verify
from metrics import measurements
from ports import inspect
from restore import CURRENT, toolchain, verify_corners

CHANGES = {
    ("b2", "c2"): ("fair page arbitration", {"mimic_store.v", "mimic_regs.vh"}),
    ("c2", "e1"): ("measured PIO behaviour", {"mimic_sm.v", "mimic_core.v", "mimic_regs.vh"}),
}
SEQ = "design__instance__count__class:sequential_cell"
SIZES = ("cells", "area_um2", "macro_um2", "wire_um", "VPWR_mV", "VGND_mV")
CORNER = (SLOW, TYP, FAST)


def inputs(work, doc):
    chip, tree = work/"chip", work/"index"
    for args, key in (([], "staged_tree"), (["--prefix=src/"], "source")):
        identity = subprocess.check_output(["git", "write-tree", *args], cwd=tree, text=True).strip()
        require(identity==doc[key], "Changed index")
    subprocess.run(["git", "diff", "--quiet", "--", "src"], cwd=tree, check=True)
    recorded = {}
    for line in (work/"evidence/source.sha256").read_text().splitlines():
        h, name = line.split("  ")
        require(name not in recorded and Path(name).parent==Path("src"), "Unexpected source manifest")
        require(h==digest(chip/name), "Changed chip input")
        recorded[name] = h
    config = {"src/config.json", "src/config_merged.json"}
    files = {p.name:digest(p) for p in (tree/"src").glob("*.v*") if p.suffix in (".v", ".vh")}
    require(recorded.keys()==config|{"src/"+k for k in files} and
            all(recorded["src/"+k]==v for k,v in files.items()), "Different RTL")
    return files


def read(work):
    meta = work/"evidence"
    doc = load(meta/"verified.json")
    require(toolchain(doc)==CURRENT and "ordinary" not in doc and "selection" not in doc
            and "guide_plan" not in doc and doc["librelane_status"]==0, "Expected ordinary dev4 route")
    variant = doc["variant"]
    spec = IDENTITY["variants"][variant]
    require(doc["source"]==spec["src"] and doc["staged_tree"]==spec["tree"], "Different source")
    verify(work, require_feedback=True)
    power = load(meta/"power.json")
    checks = load(meta/"collection.json")
    require(doc["power"]==power and not power["resumed"] and checks==doc["reported_checks"]
            and {"measure","corners","completion","power","overlaps","latches","supply","macro_drc"}<=set(checks)
            and not any(checks.values()), "Incomplete native checks")
    files = inputs(work, doc)
    run = work/"chip/runs/wokwi"
    views = doc["verified_sha256"]
    for item in ("nl", "def", "gds", "lef", "odb", "sdc"):
        path, = (run/"final"/item).iterdir()
        require(digest(path)==views[item], "Changed final "+item)
    timing = measurements(run)
    require(timing==doc["timing"] and timing["request"]==doc["requested"]
            and timing["initial"]==doc["initial"] and timing["def_sha256"]==views["def"]
            and timing["nl_sha256"]==views["nl"], "Different timing or density")
    layout, = (run/"final/def").iterdir()
    inspect(layout, timing)
    verify_corners(run, doc["corners"], views["nl"])
    sta, = run.glob("*-openroad-stapostpnr")
    sequential = load(sta/"state_out.json")["metrics"][SEQ]
    require(sequential==load(run/"final/metrics.json")[SEQ], "Sequential count mismatch")
    require(all(timing[k]==0 for k in ("drc","antenna","antenna_pins","grid","design__lvs_error__count")),
            "Layout violation")
    merged = load(meta/"config_merged.json")
    settings = load(run/"resolved.json")
    require(merged["CLOCK_PERIOD"]==settings["CLOCK_PERIOD"]==doc["clock_ns"]==20.833333
            and merged["PL_TARGET_DENSITY_PCT"]==settings["PL_TARGET_DENSITY_PCT"]==doc["requested"],
            "Changed configuration")
    canonical = json.dumps(settings, sort_keys=True, separators=(",",":"), allow_nan=False).encode()
    values = {k:timing[k] for k in SIZES}
    values["sequential"] = sequential
    for metric in ("setup_ns","hold_ns"):
        case = {c:doc["corners"][c][metric] for c in CORNER}
        values[metric] = min(case.values())
        values.update({c+"/"+metric:v for c,v in case.items()})
    return dict(variant=variant, src=spec["src"], rtl=files, toolchain=identify(),
                initial=doc["initial"], requested=doc["requested"], settings=len(settings),
                resolved_sha256=sha256(canonical).hexdigest(), merged_sha256=digest(meta/"config_merged.json"),
                receipt_sha256=digest(meta/"verified.json"), views=views, values=values)


def compare(before, after):
    pair = (before["variant"], after["variant"])
    require(pair in CHANGES, "Not an isolated change")
    name, expected = CHANGES[pair]
    for record in (before, after):
        require(record["src"]==IDENTITY["variants"][record["variant"]]["src"] and
                record["toolchain"]==identify(), "Mismatched identity")
    for k in ("initial", "requested", "settings", "merged_sha256", "resolved_sha256"):
        require(before[k]==after[k], "Different "+k)
    left, right = before["rtl"], after["rtl"]
    require(left.keys()==right.keys() and {k for k in left if left[k]!=right[k]}==expected,
            "Unexpected RTL difference")
    require(all(before["views"][k]!=after["views"][k] for k in ("def", "gds", "nl")), "Shared route")
    a, b = before["values"], after["values"]
    require(a.keys()==b.keys() and a["macro_um2"]==b["macro_um2"] and a["area_um2"]>0
            and all(math.isfinite(x) for sample in (a,b) for x in sample.values()), "Area or timing")
    delta = {k:round(b[k]-a[k], 12) for k in a}
    return dict(scope="ordinary dev4 routes before further hold repair", change=name,
                changed_rtl=sorted(expected), before=before, after=after, delta=delta,
                area_percent=100*delta["area_um2"]/a["area_um2"])


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="restored trial directory")
    parser.add_argument("after", type=Path, help="restored trial directory")
    args = parser.parse_args()
    print(json.dumps(compare(read(args.before), read(args.after)), indent=2, allow_nan=False))
