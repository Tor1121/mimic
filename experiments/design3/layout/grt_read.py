# SPDX-License-Identifier: Apache-2.0
"""Read one completed global routing step. This is not post-route STA."""
from argparse import ArgumentParser
from datetime import datetime
import json
from pathlib import Path
import re

import dev4
import grt_profile
from restore import digest, load, one, require

TRIALS = ("iters5","iters10","ndr-none")
LAYER = re.compile(r"^(Metal[1-4]|Total)\s+(\d+)\s+(\d+)\s+([\d.]+)%\s+(\d+)\s*/\s*(\d+)\s*/\s*(\d+)\s*$",re.M)
CLOCK = r"(\d+:[0-5]\d:[0-5]\d(?:\.\d+)?)"


def seconds(text):
    clock = text.strip()
    require(re.fullmatch(CLOCK,clock), "Malformed duration")
    h,m,s = clock.split(":")
    return int(h)*3600+int(m)*60+float(s)


def match(pattern, text, label):
    found = re.findall(pattern,text,re.M)
    require(len(found)==1, "Missing or repeated "+label)
    return found[0]


LIMIT = "[INFO GRT-0102] message limit (1000) reached. This message will no longer print."


def iteration_visibility(text, rounds, cap, *, prior_limit=False, complete=False):
    """`rounds` contains printed starts only. A logger is shared by both repair calls."""
    if not prior_limit and LIMIT not in text:
        return {}
    if prior_limit:
        require(not rounds and LIMIT not in text,"Starts printed after a process-wide limit")
        tail=text
    else:
        require(text.count(LIMIT)==1 and rounds,"Invalid GRT-0102 limit")
        _,tail=text.split(LIMIT)
        require("Start extra iteration " not in tail,"Starts printed after the limit")
    warnings=tail.count("Disabled NDR (to reduce congestion) for net: ")
    n=sum(rounds)
    sequences=len(rounds)
    # In the pinned router, after a reset a group of cost reductions
    # requires either cap-1 starts or 25 increases. The loop increments
    # the increase counter at most once per start. A group can contain
    # multiple nets and resets the loop to 1 with positive overflow.
    if warnings and rounds:
        n+=max(0,min(cap-1,25)-rounds[-1])
        if complete:
            n+=1
            sequences+=1
    return dict(iteration_messages=dict(limit=1000,inherited=prior_limit,
                starts_shown=sum(rounds),sequences_shown=len(rounds),
                later_reductions=warnings,starts_at_least=n,sequences_at_least=sequences))


def log_metrics(text, profile, *, prior_limit=False):
    options = grt_profile.DEFAULTS | grt_profile.OPTIONS[profile]
    cap = options["GRT_OVERFLOW_ITERS"]
    require(text.count("+ global_route -congestion_iterations ")==1,"Missing or joined command")
    call = match(r"^\+ global_route -congestion_iterations (\d+) -verbose -allow_congestion$",text,"global_route")
    require(int(call)==cap, "Wrong iteration budget")
    parts = text.split("Final congestion report:")
    require(len(parts)==2,"Expected one complete final congestion table")
    prefix,tail = parts
    rows = {}
    for layer,*row in LAYER.findall(tail):
        require(layer not in rows,"Duplicate layer")
        fields = ("resource","demand","usage_pct","max_h","max_v","overflow")
        values = [float(v) if i==2 else int(v) for i,v in enumerate(row)]
        rows[layer] = dict(zip(fields,values,strict=True))
    require(list(rows)==["Metal1","Metal2","Metal3","Metal4","Total"],"Incomplete layer table")
    for field in ("resource","demand","overflow"):
        require(sum(row[field] for k,row in rows.items() if k!="Total")==rows["Total"][field],
                "Wrong layer total for "+field)
    wire = int(match(r"Total wirelength: (\d+) um",tail,"wire length"))
    nets = int(match(r"Routed nets: (\d+)",tail,"nets"))
    elapsed = seconds(match(r"Global routing runtime = "+CLOCK+r"\s*$",tail,"router duration"))
    require(wire>0 and nets>0 and elapsed>0,"Empty routing result")
    relaxed = re.findall(r"Disabled NDR \(to reduce congestion\) for net: (\S+)",prefix)
    require(not relaxed or options["CTS_APPLY_NDR"]!="none","Unexpected clock spacing relaxation")
    passes = []
    for i,n in re.findall(r"Start extra iteration (\d+)/(\d+)",prefix):
        i,n = int(i),int(n)
        if i==1:
            passes.append(0)
        require(passes and i==passes[-1]+1 and i<=n and n==cap,"Malformed iteration sequence")
        passes[-1]=i
    return dict(profile=profile,config=options,router_seconds=elapsed,rounds=passes,
                iterations=sum(passes),relaxed=relaxed,wire_um=wire,nets=nets,layers=rows,
                **iteration_visibility(prefix,passes,cap,prior_limit=prior_limit,complete=True))


def state(path):
    saved = load(path)
    return {key:digest(Path(saved[key])) for key in ("odb","nl","sdc")}


def handover(before, after):
    """An identical ODB alone is insufficient when SDC, netlist or metrics differ."""
    require(load(before)==load(after),"Different incoming state for "+str(after.parent))


def clock_rule(cts, expected):
    require(load(cts/"config.json")["CTS_APPLY_NDR"]==expected,"Different clock rule")
    log = (cts/"openroad-cts.log").read_text()
    actual = match(r"^\+ clock_tree_synthesis .*-apply_ndr (\S+)",log,"CTS rule")
    require(actual==expected,"Clock synthesis used a different rule")


def repair_log(text, profile, *, finished):
    """The dev4 timing resizer calls global_route both before and after repair."""
    starts = list(re.finditer(r"^\+ global_route -congestion_iterations ",text,re.M))
    require(len(starts)==text.count("+ global_route -congestion_iterations "),"Joined global routes")
    calls = []
    require(len(starts)<=2,"Extra global routing call in timing repair")
    for i,begin in enumerate(starts):
        end = starts[i+1].start() if i+1<len(starts) else len(text)
        section = text[begin.start():end]
        if "Global routing runtime =" not in section:
            require(not finished and i+1==len(starts),"Incomplete routing call")
            continue
        calls.append(log_metrics(section,profile,prior_limit=LIMIT in text[:begin.start()]))
    if finished:
        require(len(calls)==2,"Missing a routing call in timing repair")
    return dict(started=len(starts),completed=calls)


def repair_calls(path, profile):
    located = list(path.glob("[0-9]*-openroad-resizertimingpostgrt"))
    if not located:
        return dict(started=0,completed=[])
    require(len(located)==1,"Repeated timing repair")
    folder = located[0]
    log = folder/"openroad-resizertimingpostgrt.log"
    done = (folder/"state_out.json").exists()
    result = repair_log(log.read_text() if log.exists() else "",profile,finished=done)
    if log.exists():
        result["log_sha256"] = digest(log)
    if done:
        result["step_seconds"] = seconds((folder/"runtime.txt").read_text())
        require(sum(c["router_seconds"] for c in result["completed"])<=result["step_seconds"]+2,
                "Repeated routing longer than the resizer step")
    return result


def read_step(folder, profile, *, archived=False):
    cfg = load(folder/"config.json")
    if profile in grt_profile.STANDARD_LAYERS:
        require((cfg["RT_MIN_LAYER"],cfg["RT_MAX_LAYER"])==("Metal2","Metal4")
                and cfg["RT_CLOCK_MIN_LAYER"] is None and cfg["RT_CLOCK_MAX_LAYER"] is None,
                "Different standard routing range")
    elif profile in ("signal-m1","signal-m1-logs","groups8-m1") or profile in grt_profile.CLUSTERS:
        require(all(cfg[k]==v for k,v in grt_profile.FLOOR.items())
                and cfg["RT_MAX_LAYER"]=="Metal4" and cfg["RT_CLOCK_MAX_LAYER"] is None,
                "Incorrect signal or clock range")
    require(cfg["GRT_OVERFLOW_ITERS"]==(grt_profile.DEFAULTS|grt_profile.OPTIONS[profile])["GRT_OVERFLOW_ITERS"],
            "Different iteration cap")
    log = folder/"openroad-globalrouting.log"
    result = log_metrics(log.read_text(),profile)
    stats = load(folder/"openroad-globalrouting.process_stats.json")
    times = stats["time"]
    wall = seconds((folder/"runtime.txt").read_text())
    process = seconds(times["runtime"])
    cpu = sum(seconds(times["cpu_time_"+k]) for k in ("user","system"))
    require(0<process<=wall+1 and 0<cpu and result["router_seconds"]<=wall+1, "Inconsistent runtimes")
    files = ["openroad-globalrouting.log","openroad-globalrouting.process_stats.json","runtime.txt",
             "state_in.json","state_out.json","config.json"]
    if not archived:
        files.append("after_grt.guide")
    hashes = {name:digest(folder/name) for name in files}
    return dict(**result,step_seconds=wall,process_seconds=process,cpu_seconds=round(cpu,6),
                peak=stats["peak_resources"],evidence=hashes)


def step(run, name):
    dirs = list(run.glob("[0-9]*-openroad-"+name))
    require(len(dirs)==1, "Expected one "+name+" in "+str(run))
    return dirs[0]


def archived(folder):
    """A later stop still leaves a measurement of the first completed route."""
    path = one(folder,"stage.txt").parent
    initial = load(path/"config_merged.json")
    resolved = load(path/"resolved.json")
    tools = dev4.identify()
    require(load(path/"toolchain.json")==tools and (path/"image.txt").read_text().strip()==tools["image"],
            "Wrong dev4 image")
    dev4.validate(initial,classify=True)
    dev4.validate(resolved,resolved=True,classify=True)
    profile = grt_profile.identify(initial)
    require(grt_profile.identify(resolved,resolved=True)==profile, "Wrong resolved router setting")
    key = (path/"variant.txt").read_text().strip()
    doc = load(dev4.HERE.parent/"identity.json")["variants"][key]
    require([x.split()[-1] for x in (path/"stage.txt").read_text().splitlines()][-2:]==[doc["tree"],doc["src"]],
            "Wrong staged design")
    require(initial["PL_TARGET_DENSITY_PCT"]==resolved["PL_TARGET_DENSITY_PCT"], "Different density")
    require(load(step(path,"cts")/"config.json")["CTS_APPLY_NDR"]==resolved["CTS_APPLY_NDR"],
            "Changed CTS rule")
    routing = read_step(step(path,"globalrouting"),profile,archived=True)
    repair = repair_calls(path,profile)
    wall = status = None
    if (path/"end").is_file() and (path/"exit.code").is_file():
        first,last = [datetime.fromisoformat((path/f).read_text().strip()) for f in ("start","end")]
        wall = (last-first).total_seconds()
        status = int((path/"exit.code").read_text().strip())
        require(wall+2>=routing["step_seconds"]+repair.get("step_seconds",0),
                "Global routing longer than full flow")
        if status==0:
            require(resolved["RUN_POST_GRT_RESIZER_TIMING"] and resolved["GRT_RESIZER_RUN_GRT"]
                    and "step_seconds" in repair,"Expected both repair routes")
    total = sum(c["router_seconds"] for c in [routing,*repair["completed"]])
    return dict(scope="hosted global routing only",variant=key,src=doc["src"],version=tools["version"],
                pdk=tools["pdk"],requested=initial["PL_TARGET_DENSITY_PCT"],flow_seconds=wall,
                exit_code=status,route=routing,repair=repair,completed_router_seconds=total)


def local(work, choices):
    chip = work/"chip"
    root = chip/"runs"
    evidence = work/"evidence"
    require(load(evidence/"toolchain.json")==dev4.identify(),"Different toolchain")
    require(load(evidence/"flow-inputs.json")==dev4.fingerprint(chip),"Different flow")
    doc = load(dev4.HERE.parent/"identity.json")["variants"]["e1"]
    require((evidence/"variant.txt").read_text().strip()=="e1" and
            [x.split()[-1] for x in (evidence/"stage.txt").read_text().splitlines()][-2:]==[doc["tree"],doc["src"]],
            "Different source")
    original = load(evidence/"config_merged.json")
    require(original==load(chip/"src/config_merged.json") and grt_profile.identify(original)=="original",
            "Changed input")
    dev4.validate(original,classify=True)
    require(len(choices)==len(set(choices)) and set(choices)<=set(grt_profile.OPTIONS) and choices, "Unexpected trials")
    pre = step(root/"base","detailedplacement")/"state_out.json"
    start = state(pre)
    outcomes = {}
    reference = load(root/"base/resolved.json")
    dev4.validate(reference,resolved=True,classify=True)
    require(grt_profile.identify(reference,resolved=True)=="original" and
            reference["PL_TARGET_DENSITY_PCT"]==49, "Unexpected initial setting")
    for name in ("base",*choices):
        require((root/(name+".exit")).read_text().strip()=="0","Flow did not finish "+name)
        run = root/name
        begin,end = [datetime.fromisoformat((root/(name+ext)).read_text().strip()) for ext in (".start",".end")]
        require(end>=begin,"Clock reversal")
        if name=="base":
            continue
        cfg = load(run/"resolved.json")
        dev4.validate(cfg,resolved=True,classify=True)
        expected = grt_profile.OPTIONS[name]
        require(grt_profile.identify(cfg,resolved=True)==name and cfg==reference|expected,
                "Additional resolved change for "+name)
        require(load(chip/"src"/("config_"+name+".json"))==original|expected,"Changed merged settings")
        routed = step(run,"globalrouting")
        shared = name in ("original","iters10")
        tree = root/("iters5" if shared else name)
        cts = step(tree,"cts")
        handover(pre,cts/"state_in.json")
        require(state(cts/"state_in.json")==start,"Different input to CTS")
        clock_rule(cts,cfg["CTS_APPLY_NDR"])
        before = state(routed/"state_in.json")
        if shared:
            require(load(tree/"resolved.json")==reference|grt_profile.OPTIONS["iters5"],
                    "Different half-tree settings")
            first = step(root/"iters5","globalrouting")
            handover(first/"state_in.json",routed/"state_in.json")
            require(before==state(first/"state_in.json"),"Different global routing input")
        data = read_step(routed,name)
        outcomes[name] = dict(**data,begin=begin.isoformat(),end=end.isoformat(),
                              input_sha256=before,output_sha256=state(routed/"state_out.json"))
    return dict(scope="local global routing only",version=dev4.VERSION,pdk=dev4.identify()["pdk"],
                requested=49,src=doc["src"],placed_sha256=start,trials=outcomes)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("trials",nargs="*",help="Default all three")
    p.add_argument("--archive",action="store_true",help="Read a later full-flow report archive")
    a=p.parse_args()
    if a.archive and a.trials:
        p.error("Archive mode takes only the report folder")
    result = archived(a.work) if a.archive else local(a.work,a.trials or TRIALS)
    print(json.dumps(result,indent=2,allow_nan=False))
