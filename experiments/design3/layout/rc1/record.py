# SPDX-License-Identifier: Apache-2.0
"""Record both extractions, even if a route fails after the first one."""
from datetime import datetime
from pathlib import Path
import json
import math
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parents[2] / "design2"
sys.path[:0] = [str(HERE.parent), str(PRIOR)]
import clock_compare
import congestion
import corners
from rc1.inputs import BASIS, KIT, SOURCE, VERSION, RELEASE, check, require
from restore import digest, load


def write(out, record):
    out.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n")


def timing(metrics):
    keys = ("route__drc_errors", "antenna__violating__nets", "antenna__violating__pins",
            "design__max_fanout_violation__count", "design__max_slew_violation__count",
            "design__max_cap_violation__count", "route__wirelength")
    return dict(corners=clock_compare.corner_metrics(metrics),
                counts={k: metrics[k] for k in keys if k in metrics})


def layers(log):
    parts = log.split("Final congestion report:")[1:]
    return [congestion.congestion("Final congestion report:" + part) for part in parts]


def label(version):
    require(version in (VERSION,RELEASE), "Unsupported measurement version")
    return "release" if version==RELEASE else "rc1"


def read(out,version=VERSION):
    """Only an explicit post-route STA output may populate the after row."""
    label(version)
    report = dict(version=version, pdk=KIT, source=SOURCE, layout=BASIS, request=49)
    for item in ("start", "end", "exit.code"):
        if (out/item).is_file():
            report[item] = (out/item).read_text().strip()
    if "end" in report:
        duration = datetime.fromisoformat(report["end"]) - datetime.fromisoformat(report["start"])
        report["seconds"] = int(duration.total_seconds())
        require(report["seconds"] > 0, "Nonpositive elapsed time")
    for key, pattern in (("before", "*-project-repairrouting/trial-metrics.json"),
                         ("after", "*-openroad-stapostpnr/state_out.json")):
        files = list(out.glob(pattern))
        if files:
            path, = files
            data = load(path)
            report[key] = dict(timing(data if key == "before" else data["metrics"]),
                               sha256=digest(path))
    paths = list(out.glob("*-project-repairrouting/repairs.json"))
    if paths:
        path, = paths
        options = load(path)
        require(len(options["MIMIC_REPAIR_SIZES"]) % 3 == 0, "Incomplete sizing command")
        report["plan"] = dict(split=options["MIMIC_REPAIR_NETS"],
                              sizes=len(options["MIMIC_REPAIR_SIZES"])//3,
                              holds=len(options["MIMIC_HOLD_PINS"]), sha256=digest(path))
    for path in sorted(out.glob("*-openroad-globalrouting/openroad-globalrouting.log")):
        report["global"] = layers(path.read_text())
    for path in sorted(out.glob("*-openroad-detailedrouting/state_out.json")):
        report["outer_drt"] = load(path)["metrics"]["route__drc_errors"]
    if version==RELEASE:
        for path in out.glob("*-openroad-repairantennaspostdrt/state_out.json"):
            report["post_antenna_drt"] = load(path)["metrics"]["route__drc_errors"]
        for path in out.glob("*-project-repairrouting/probe-01-openroad-detailedrouting/state_out.json"):
            report["probe_drt"] = load(path)["metrics"]["route__drc_errors"]
        for path in out.glob("*-project-repairrouting/guides-*/guide-audit.json"):
            audit = load(path)
            report[path.parent.name] = {k:audit[k] for k in (
                "input_odb","status","counts","guide_count","overlay")}
    if (out/"resolved.json").is_file():
        cfg = load(out/"resolved.json")
        report["settings"] = {k:cfg[k] for k in (
            "CTS_APPLY_NDR", "CTS_SINK_CLUSTERING_SIZE", "DRT_OPT_ITERS", "RT_MIN_LAYER",
            "RT_MAX_LAYER", "PL_TARGET_DENSITY_PCT", "GRT_OVERFLOW_ITERS") if k in cfg}
        report["resolved_version"] = cfg["meta"].get("librelane_version")
    return report


def preserve_partial(work, run):
    """If the native flow stopped, retain actual files without creating a final directory."""
    seen = set()
    table = {}
    for step in sorted(run.glob("[0-9]*-*/state_out.json"),
                       key=lambda item:int(item.parent.name.split("-",1)[0]),reverse=True):
        row = load(step)
        for key in ("def","nl","pnl","sdc","gds","spef","odb","lef"):
            view = row.get(key)
            if key in seen or not view:
                continue
            if key=="spef":
                view = view["nom_*"]
            path = Path(view)
            if not path.is_file():
                continue
            require(path.resolve().is_relative_to(run.resolve()),"Unexpected view outside build")
            dest = work/"partial"/key/path.name
            dest.parent.mkdir(parents=True)
            shutil.copyfile(path, dest)
            require(digest(path)==digest(dest), "Changed partial view")
            table[key] = dict(step=step.parent.name, file=str(path.relative_to(run)), sha256=digest(dest))
            seen.add(key)
    if table:
        write(work/"partial/views.json",table)


def capture(work,version=VERSION):
    out = work/"evidence"
    chip = work/"chip"
    run = chip/"runs/wokwi"
    shutil.copyfile(chip/"flow.log", out/"flow.log")
    for glob in ("*.json", "*.log", "*/state_*.json", "*/config.json", "*/runtime.txt",
                 "*/guides-*/*.log", "*/guides-*/*.json", "*/probe-*/*.json", "*/probe-*/*.log",
                 "*/apply/state_*.json", "*/apply/config.json", "*/guides-*/runtime.txt",
                 "*-openroad-repairantennaspostdrt/*/*.log", "*-openroad-repairantennaspostdrt/*/*.json",
                 "*/trial-metrics.json", "*/repairs.json", "*/apply/*.log", "*/*.log",
                 "*/*-grid-errors.rpt", "*/irdrop.rpt", "*/feedback.txt", "*/cif_scale.txt",
                 "*-openroad-stapostpnr/*/*.rpt", "*-openroad-stapostpnr/*/*.log",
                 "*-magic-drc/reports/drc.magic.rpt", "*-netgen-lvs/reports/lvs.*",
                 "*-yosys-synthesis/reports/stat.rpt", "final/metrics.json"):
        for path in run.glob(glob):
            if path.is_file():
                dest = out/path.relative_to(run)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dest)
    final = run/"final"
    hashes = {str(p.relative_to(final)):digest(p) for p in sorted(final.rglob("*")) if p.is_file()}
    write(out/"final-hashes.json", hashes)
    if not (final/"metrics.json").is_file():
        preserve_partial(work,run)
    data = read(out,version)
    write(out/(label(version)+".json"), data)
    print(label(version).upper(), json.dumps(data, allow_nan=False))


def checks(work,version=VERSION):
    chip = work/"chip"
    run = chip/"runs/wokwi"
    out = work/"evidence"
    maps = sorted((chip/"verif/layout").glob("*.supply.json"))
    supply = chip/"verif/layout/macro_supply.py"
    nl, = run.glob("final/nl/*.nl.v")
    layout, = run.glob("final/def/*.def")
    drc, = run.glob("*-magic-drc/reports/drc.magic.rpt")
    feedback, = run.glob("*-magic-spiceextraction/feedback.txt")
    calls = {
        "measure": [PRIOR/"measure.py", run], "corners": [PRIOR/"corners.py", run],
        "latches": [chip/"verif/netlist/check_latches.py", nl],
        "supply": [supply, "check", layout, *maps],
        "macro_drc": [supply, "drc", layout, drc, *maps],
        "overlaps": [supply, "overlaps", layout, feedback, *maps],
        "completion": [PRIOR/"reserve/completion.py", run],
    }
    statuses = {}
    for key, command in calls.items():
        dest = out/(key + (".json" if key in ("measure","corners","completion") else ".log"))
        err = out/(key+".err")
        with dest.open("w") as f, err.open("w") as e:
            statuses[key] = subprocess.run([sys.executable,"-B",*command], cwd=chip,
                                           stdout=f, stderr=e).returncode
        print(key, statuses[key], dest.read_text()[-1900:], err.read_text()[-700:])
    write(out/"collection.json", statuses)
    require(not any(statuses.values()), "At least one route check failed")
    cfg = load(out/"resolved.json")
    check(cfg, resolved=True, version=version)
    require(cfg["RUN_POST_GRT_RESIZER_TIMING"] is False and
            not list(out.glob("*-openroad-resizertimingpostgrt/state_out.json")),
            "Unexpected post-global timing pass")
    report = read(out,version)
    report_path = out/(label(version)+".json")
    require(report==load(report_path) and report["exit.code"]=="0", "Unfinished native run")
    require([s.split()[-1] for s in (out/"stage.txt").read_text().splitlines()][-1]==SOURCE and
            (out/"flow-revision").read_text().strip()==BASIS and
            (out/"selection.txt").read_text().strip()==version+" "+KIT, "Wrong inputs")
    require(report["global"] and all(x["Metal1"]["demand"]==0 for x in report["global"]),
            "Unexpected first-layer routing")
    row = load(out/"measure.json")
    print("MEASURE", json.dumps(row, allow_nan=False))
    require(corners.verified(dict(row, corners=load(out/"corners.json"))), "Unverified corners")
    for k in ("grid","drc","open","antenna","antenna_pins","setup_fail","hold_fail","slew","cap",
              "fanout","design__lvs_error__count","magic__illegal_overlap__count"):
        require(row[k]==0, "Failed check "+k)
    for rail in ("VPWR","VGND"):
        require(row[rail+"_connected"] and math.isfinite(row[rail+"_mV"]), "Rail check failed")
    require("before" in report and report["outer_drt"]==report["after"]["counts"]["route__drc_errors"]==0,
            "Missing or failed detailed route")
    stages = ("project-extendpowerstripes","mimic-sramcheckpowergrid","project-repairrouting",
              "openroad-detailedrouting","openroad-rcx","openroad-stapostpnr",
              "mimic-openroad-irdropreport","mimic-magic-spiceextraction","netgen-lvs","checker-lvs")
    order = []
    for name in stages:
        state, = out.glob("[0-9]*-"+name+"/state_out.json")
        order.append(int(state.parent.name.split("-")[0]))
    require(order==sorted(set(order)), "Unexpected flow sequence")
    require(load(next(out.glob("*-project-extendpowerstripes/state_out.json")))==
            load(next(out.glob("*-mimic-sramcheckpowergrid/state_in.json"))), "Wrong grid input")
    hashes = load(out/"final-hashes.json")
    views = {}
    for key in ("def","gds","nl","pnl","sdc","spef","lef","odb"):
        rel, = [k for k in hashes if k.startswith(key+"/")]
        require(digest(run/"final"/rel)==hashes[rel], "Changed final "+key)
        views[key] = hashes[rel]
    require(row["nl_sha256"]==views["nl"] and row["def_sha256"]==views["def"], "Different route")
    print("FINAL", json.dumps(views))
    if version==RELEASE:
        from release.observed import bindings
        require(report["probe_drt"]==report["before"]["counts"]["route__drc_errors"] and
                report["post_antenna_drt"]==0, "Mismatch in route counts")
        write(out/"guide-bindings.json",bindings(out))
    stamp = dict(verified_sha256=views, version=version, stage=SOURCE, basis=BASIS, timing=row)
    stamp[label(version)+"_sha256"] = digest(report_path)
    write(out/"verified.json", stamp)


if __name__ == "__main__":
    require(sys.argv[3:] in ([],["--release"]), "Unknown build version")
    version = RELEASE if sys.argv[3:] else VERSION
    {"capture":capture,"checks":checks}[sys.argv[1]](Path(sys.argv[2]).resolve(),version)
