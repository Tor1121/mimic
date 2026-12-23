# SPDX-License-Identifier: Apache-2.0
"""Compare extracted E1 clocks after continuing a shared local 49% placement."""
from argparse import ArgumentParser
from decimal import Decimal
import json
from pathlib import Path

import clock_compare
import dev4
import grid
import grt_profile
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


def read(work, name, *, finished=False):
    chip=work/"chip"
    placement=grt_read.local(work,[name])
    run=chip/"runs"/name
    post=run.with_name(name+"-post")
    require(placement==load(run.with_name(name+"-post.measurement.json")),"Changed router inputs")
    cfg = load(post/"resolved.json")
    require(cfg==load(run/"resolved.json"),"Changed constraints after GRT")
    join(grt_read.step(run,"globalrouting"),post,grt_read.step(post,"stapostpnr"))
    routed=grt_read.step(post,"detailedrouting")
    require((routed/"state_out.json").is_file() and (routed/"runtime.txt").is_file(),"No detailed route")
    repair=grt_read.repair_calls(post,name)
    require("step_seconds" in repair,"Repair routing did not finish")
    sta = clock_compare.read_sta(post)
    timing=load(grt_read.step(post,"stapostpnr")/"state_in.json")
    hashes={k:digest(Path(timing[k])) for k in ("odb","def","sdc","nl")}
    checks=physical(chip,post) if finished else None
    return dict(profile=name,src=placement["src"],requested=49,version=dev4.VERSION,pdk=placement["pdk"],
                clock_ns=cfg["CLOCK_PERIOD"],placed_sha256=placement["placed_sha256"],
                views_sha256=hashes,merged=load(chip/"src"/("config_"+name+".json")),
                flow_inputs=dev4.fingerprint(chip),resolved=cfg,checks=checks,
                repair_router_seconds=[c["router_seconds"] for c in repair["completed"]],**sta)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("name",choices=list(grt_profile.OPTIONS))
    p.add_argument("--default",action="store_true",help="Compare against the full 50-iteration clock rule")
    p.add_argument("--finished",action="store_true",help="Also check completed local physical steps")
    a=p.parse_args()
    trial=read(a.work,a.name,finished=a.finished)
    result=dict(scope="Local post-route measurement, no hosted qualification",
                trial=clock_compare.public(trial))
    if a.default:
        reference=read(a.work,"original",finished=a.finished)
        result.update(reference=clock_compare.public(reference),
                      comparison=clock_compare.compare(reference,trial))
    print(json.dumps(result,indent=2,allow_nan=False))
