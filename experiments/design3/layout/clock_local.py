# SPDX-License-Identifier: Apache-2.0
"""Compare extracted E1 clocks after continuing a shared local 49% placement."""
from argparse import ArgumentParser
from decimal import Decimal
import json
from pathlib import Path

import clock_compare
import dev4
import grid
import grt_read
import macro_feedback
import power
from restore import digest, load, require


def join(before, continuation, through):
    """Require a continuous run from the router output up to the measured step."""
    steps = sorted((p for p in continuation.glob("[0-9]*-*") if p.is_dir()),
                   key=lambda p:int(p.name.partition("-")[0]))
    require(steps and steps[0]==grt_read.step(continuation,"checkantennas"),
            "Unexpected first step after global routing")
    previous = before
    for index,current in enumerate(steps,1):
        require(int(current.name.partition("-")[0])==index,"Missing step")
        grt_read.handover(previous/"state_out.json", current/"state_in.json")
        previous = current
        if current==through:
            return
    raise ValueError("Did not reach the requested measurement")


def physical(chip, post):
    """Extra local readback. The full hosted build and review remain separate."""
    base = chip/"runs/base"
    def logged(ext):
        return post.with_name(post.name+"."+ext)
    require(logged("exit").read_text().strip()=="0","Native flow incomplete")
    for key in ("latches","supply","drc","overlaps"):
        require(logged(key+".log").is_file(),"Missing "+key)
    begin = power.step(base,grid.STEP)
    grt_read.handover(power.step(base,"project-extendpowerstripes")/"state_out.json",
                      begin/"state_in.json")
    early=grid.check_grid(begin,fresh=False)
    power.zero(power.output(power.step(base,"checker-powergridviolations"))["metrics"],dev4.GRID)
    repair=power.step(post,"project-repairrouting")
    require(load(repair/"trial-metrics.json") and load(repair/"repairs.json"),"Missing repair results")
    ready=grid.check(post,logged("grid"))
    require(ready==load(logged("grid.json")),"Different final grid")
    ir=grt_read.step(post,"irdropreport")/"irdrop.rpt"
    report=ir.read_text()
    for net in grid.NETS:
        grid.rail(report,net)
        require("analyze_power_grid -net "+net in report,"No analysis for "+net)
    require(report.count("Worstcase IR drop")==len(grid.NETS),"Incomplete IR report")
    final = load(post/"final/metrics.json")
    for key in (dev4.GRID,power.LVS,"route__drc_errors","antenna__violating__nets","antenna__violating__pins"):
        power.zero(final,key)
    extract = power.step(post,"magic-spiceextraction")
    for name in ("magic-spiceextraction","checker-illegaloverlap"):
        require(power.output(power.step(post,name))["metrics"][power.OVERLAP]==final[power.OVERLAP],
                "Changed overlap count")
    require(Decimal((extract/"cif_scale.txt").read_text().strip())==Decimal("0.005"),
            "Wrong extraction scale")
    design, = (post/"final/def").glob("*.def")
    timed_def = power.output(grt_read.step(post,"stapostpnr"))["def"]
    require(load(extract/"state_in.json")["def"]==timed_def and digest(design)==digest(Path(timed_def)),
            "Wrong DEF for extraction")
    review=macro_feedback.inspect(chip/"verif/layout",design,extract/"feedback.txt",final[power.OVERLAP])
    require(review["log_sha256"]==digest(logged("overlaps.log")),"Changed overlap review")
    lvs = power.step(post,"netgen-lvs")
    spice=power.output(extract)["spice"]
    require(spice and spice==load(lvs/"state_in.json")["spice"],"Different LVS input")
    netgen=lvs/"reports/lvs.netgen.rpt"
    require("Netlists match" in netgen.read_text() and load(lvs/"reports/lvs.netgen.json"),"No Netgen match")
    for name in ("netgen-lvs","checker-lvs"):
        power.zero(power.output(power.step(post,name))["metrics"],power.LVS)
    return dict(first_grid=early, final_grid=ready, overlaps=review,
                ir_sha256=digest(ir), lvs_sha256=digest(netgen))


def probe_metrics(folder):
    """The custom step retains only the metrics from its temporary extraction."""
    path=folder/"trial-metrics.json"
    metrics=load(path)
    drc=metrics["route__drc_errors"]
    length=metrics["route__wirelength"]
    require(type(drc) is int and drc>=0 and type(length) is int and length>0,
            "Missing detailed route measurements")
    corners=clock_compare.corner_metrics(metrics)
    # No raw skew pairs survive the temporary directory. Do not infer them.
    limits=clock_compare.limiting(corners)
    return dict(probe_sha256=digest(path), drc=drc, wire_um=length,
                corners=corners, limiting=limits, skew_pins={c:{} for c in corners},
                setup_ns=limits["setup_ns"]["value"], hold_ns=limits["hold_ns"]["value"])


def with_reports(project):
    """Join the probe's optional raw local copy back to its own retained metrics."""
    post=project.parent
    copy=post.with_name(post.name+".probe")
    steps=sorted(p for p in copy.glob("[0-9]*-*") if p.is_dir())
    names=[p.name.split("-",1)[1] for p in steps]
    require(names==["openroad-detailedrouting","odb-removeroutingobstructions",
                    "openroad-checkantennas","odb-reportdisconnectedpins","odb-reportwirelength",
                    "openroad-fillinsertion","odb-cellfrequencytables","openroad-rcx",
                    "openroad-stapostpnr"],"Unexpected provisional stages")
    prev=project/"guides"
    for n,step in enumerate(steps,1):
        require(step.name.startswith(f"{n:02}-"),"Wrong step number")
        grt_read.handover(prev/"state_out.json",step/"state_in.json")
        prev=step
    require(load(prev/"state_out.json")["metrics"]==load(project/"trial-metrics.json"),
            "Different provisional metrics")
    data=probe_metrics(project)
    sta=clock_compare.read_sta(copy)
    for key in ("corners","drc","limiting","setup_ns","hold_ns"):
        require(sta[key]==data[key],"Probe differs at "+key)
    return data|sta


def origin(work, name, *, probe):
    """Check the layout, all global calls and the chain to the measurement."""
    chip=work/"chip"
    placement=grt_read.local(work,[name])
    run=chip/"runs"/name
    post=run.with_name(name+"-post")
    require(placement==load(run.with_name(name+"-post.measurement.json")),"Changed router inputs")
    cfg = load(post/"resolved.json")
    require(cfg==load(run/"resolved.json"),"Changed constraints after GRT")
    through=power.step(post,"project-repairrouting") if probe else grt_read.step(post,"stapostpnr")
    join(grt_read.step(run,"globalrouting"),post,through)
    repair=grt_read.repair_calls(post,name)
    require("step_seconds" in repair,"Repair routing did not finish")
    record=dict(profile=name,src=placement["src"],requested=49,version=dev4.VERSION,pdk=placement["pdk"],
                clock_ns=cfg["CLOCK_PERIOD"],placed_sha256=placement["placed_sha256"],
                merged=load(chip/"src"/("config_"+name+".json")),
                flow_inputs=dev4.fingerprint(chip),resolved=cfg,
                repair_router_seconds=[c["router_seconds"] for c in repair["completed"]])
    require(record["flow_inputs"]==load(work/"evidence/flow-inputs.json"),"Changed flow inputs")
    return record, through


def read(work, name, *, finished=False, probe=False, reports=False):
    require(not (finished and probe),"A routing probe is never a finished layout")
    require(not reports or probe,"Use --probe for the temporary reports")
    record, through = origin(work, name, probe=probe)
    chip, post = work/"chip", through.parent
    if probe:
        guides=through/"guides"
        grt_read.handover(through/"state_in.json",guides/"state_in.json")
        measure=with_reports if reports else probe_metrics
        return dict(**record,probe_inputs_sha256=grt_read.state(guides/"state_out.json"),
                    **measure(through))
    routed=grt_read.step(post,"detailedrouting")
    require((routed/"state_out.json").is_file() and (routed/"runtime.txt").is_file(),"No detailed route")
    sta=clock_compare.read_sta(post)
    timing=load(through/"state_in.json")
    hashes={k:digest(Path(timing[k])) for k in ("odb","def","sdc","nl")}
    checks=physical(chip,post) if finished else None
    return dict(**record,views_sha256=hashes,checks=checks,**sta)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("name",choices=("original","ndr-none","iters5","iters10"))
    p.add_argument("--default",action="store_true",help="Compare against the full 50-iteration clock rule")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--finished",action="store_true",help="Also check completed local physical steps")
    mode.add_argument("--probe",action="store_true",help="Only the first detailed route before repairs")
    p.add_argument("--reports",action="store_true",help="Validate the raw local copy saved by probe_reports.py")
    a=p.parse_args()
    trial=read(a.work,a.name,finished=a.finished,probe=a.probe,reports=a.reports)
    scope=("Local provisional detailed route before repairs, raw reports, no qualification" if a.reports
           else "Local provisional detailed route before repairs, metrics only, no qualification" if a.probe
           else "Local post-route measurement, no hosted qualification")
    result=dict(scope=scope,
                trial=clock_compare.public(trial))
    if a.default:
        reference=read(a.work,"original",finished=a.finished,probe=a.probe,reports=a.reports)
        result.update(reference=clock_compare.public(reference),
                      comparison=clock_compare.compare(reference,trial))
    print(json.dumps(result,indent=2,allow_nan=False))
