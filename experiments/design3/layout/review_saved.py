# SPDX-License-Identifier: Apache-2.0
"""Read a stopped 49% E1 pilot using its own two verified archives."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import clock_compare
import explore
import grid
import power
import route_failure
from routing import iterations
import partial_grt
from reopen import archives
from restore import digest, load, one, require


def progress(text):
    """Only complete iteration summaries count. Do not round up a progress line."""
    passes = []
    for log in text.split("Start detail routing.")[1:]:
        counts = [int(n) for n in re.findall(r"Number of violations = (\d+)\.\s*$",log,re.M)]
        passes.append(dict(summary_count=len(counts), markers=counts))
    return passes


def timing(metrics):
    fields = ("timing__setup__ws__corner:", "timing__hold__ws__corner:",
              "clock__skew__worst_setup__corner:", "clock__skew__worst_hold__corner:",
              "design__max_fanout_violation__count__corner:")
    names = ("design__instance__area__stdcell", "design__instance__count__stdcell",
             "route__wirelength", "route__drc_errors", "antenna__violating__pins",
             "antenna__violating__nets", "power__total", "design__power_grid_violation__count")
    return {k:v for k,v in metrics.items() if k.startswith(fields) or k in names}


def plan(options):
    nets = options["MIMIC_REPAIR_NETS"]
    sizes = options["MIMIC_REPAIR_SIZES"]
    require(len(sizes)%3 == 0, "Incomplete sizing record")
    return dict(nets=nets, sizes=len(sizes)//3, hold_pins=len(options["MIMIC_HOLD_PINS"]))


def details(text):
    """Separate full iteration tables, aborted iterations and repeated passes."""
    result = []
    for call in iterations.read(text):
        totals = iterations.totals(call)
        done = [row for row in call if "elapsed" in row]
        cost = {}
        for row in done:
            mode = row["mode"]
            cost[mode] = cost.get(mode,0)+row["elapsed"]
        require(sum(cost.values())==totals["elapsed"],"Different per-mode time")
        result.append(dict(**totals,mode_seconds=cost,
                           elapsed_seconds=[row["elapsed"] for row in done],
                           tail=call[-2:]))
    return result


def check_physical_progress(base):
    """Check only completed steps in the stopped job. No final verdict here."""
    pdn = power.step(base,grid.STEP)
    before = power.output(power.step(base,"project-extendpowerstripes"))
    require(before==load(pdn/"state_in.json"),"Different grid input after stripe extension")
    rails = grid.check_grid(pdn,fresh=False)
    power.zero(power.output(power.step(base,"checker-powergridviolations"))["metrics"],grid.GRID)
    print("GRID",json.dumps(rails))
    sta = list(base.glob("*-openroad-stapostpnr/state_out.json"))
    if sta:
        timed, = sta
        summary = clock_compare.public(clock_compare.read(base))
        print("CLOCKS",json.dumps(summary,allow_nan=False))
        if list(base.glob("*-openroad-irdropreport/state_out.json")):
            rails = route_failure.check_power(base,load(timed))
            print("POWER",json.dumps(rails,allow_nan=False))


def locations(diagnostic):
    """Pair each surviving report with its own detailed router invocation."""
    from routing import marker_grid
    paths = list(diagnostic.rglob("periodic-markers.tar.gz"))
    if not paths:
        return None
    path, = paths
    groups = sorted(set((stage,call) for (stage,call,n),_ in marker_grid.members(path)))
    result = []
    for stage, call in groups:
        pattern = ("*-project-repairrouting/tmp*/runs/wokwi/01-openroad-detailedrouting"
                   if stage=="probe" else "*-openroad-detailedrouting")
        log, = (diagnostic/"chip/runs/wokwi").glob(pattern+"/openroad-detailedrouting.log")
        result.append(marker_grid.read(path,log.read_bytes(),stage,call))
    return result


def decisions(flow, metrics, proposed):
    """Recompute the electrical prefix of the actual repair options from all three corners."""
    from routing import repair_targets
    trace = repair_targets.trace(flow)
    names, reports, leaves = repair_targets.targets(trace,metrics)
    require(proposed[:len(names)]==names, "Different prefix in repair list")
    categories = {}
    for corner, nets in reports.items():
        categories[corner] = dict(leaf_fanout=len(leaves[corner]),
                                  nets={k:sum(t==k for t,n in nets) for k in repair_targets.PRIORITY})
    return dict(electrical=names,remaining=proposed[len(names):],corners=categories)


def inspect(record, cache, fetch):
    rows = record["archives"]
    names = ["d3-e1-49-"+k for k in ("reports","diagnostics")]
    require(set(archives.validate(rows)) == set(names) and all(r["name"]==r["folder"] for r in rows),
            "Expected the two E1 archives")
    require(len({(r["run"],r["head"]) for r in rows})==1, "Distinct builds")
    with TemporaryDirectory() as tmp:
        work = Path(tmp)/"unpacked"
        archives.restore(rows,work,[],cache,fetch)
        reports, diagnostic = (work/name for name in names)
        routed = dict(archives=rows,**partial_grt.read(reports,diagnostic))
        if set(record) != {"archives"}:
            require(record == routed, "Router record changed")
        evidence = one(reports,"stage.txt").parent
        build = explore.inspect_reports(evidence)
        print("ROUTER",json.dumps(routed,allow_nan=False))
        print("BUILD",json.dumps(build,allow_nan=False))
        for suffix in ("*-project-repairrouting/trial-metrics.json","*-openroad-stapostpnr/state_out.json"):
            for path in sorted(evidence.glob(suffix)):
                data = load(path)
                values = data["metrics"] if path.name=="state_out.json" else data
                print("TIMING",path.parent.name,digest(path),json.dumps(timing(values),allow_nan=False))
        for path in sorted(evidence.glob("*-project-repairrouting/repairs.json")):
            print("PROPOSAL",digest(path),json.dumps(plan(load(path))))
        flow = evidence/"flow.log"
        print("FLOW DETAIL",digest(flow),json.dumps(progress(flow.read_text())))
        for log in sorted(diagnostic.rglob("openroad-detailedrouting.log")):
            print("DETAIL",log.relative_to(diagnostic),digest(log),json.dumps(progress(log.read_text())))
        for log in sorted(evidence.glob("error.log")):
            print("ERRORS",digest(log))
            for row in log.read_text(errors="replace").splitlines()[-15:]:
                print("ERROR",json.dumps(row[:350]))
        print("ITERATIONS",json.dumps(details(flow.read_text())))
        check_physical_progress(evidence)
        for p in evidence.glob("*-project-repairrouting/repairs.json"):
            metrics = load(p.with_name("trial-metrics.json"))
            print("PREFIX",json.dumps(decisions(flow.read_bytes(),metrics,load(p)["MIMIC_REPAIR_NETS"])))
        print("LOCATIONS",json.dumps(locations(diagnostic)))


if __name__=="__main__":
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("record",type=Path)
    ap.add_argument("--cache",type=Path,default=Path.cwd())
    ap.add_argument("--fetch",action="store_true")
    args = ap.parse_args()
    inspect(load(args.record),args.cache,args.fetch)
