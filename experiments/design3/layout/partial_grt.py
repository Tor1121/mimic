# SPDX-License-Identifier: Apache-2.0
"""Recover router observations from a stopped E1 job. Never complete a missing row."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import dev4
import explore
import grt_profile
import grt_read
from reopen import archives
from restore import digest, load, one, require

START = re.compile(r"^\+ global_route -congestion_iterations (\d+) -verbose -allow_congestion$", re.M)


def scan(log, profile):
    """An iteration marker records an attempt, not its successful completion."""
    starts = list(START.finditer(log))
    require(len(starts)==log.count("+ global_route -congestion_iterations "),
            "Truncated or joined command line")
    expected = grt_profile.DEFAULTS | grt_profile.OPTIONS[profile]
    out = []
    for i,begin in enumerate(starts):
        text = log[begin.start():starts[i+1].start() if i+1<len(starts) else len(log)]
        cap = int(begin[1])
        require(cap==expected["GRT_OVERFLOW_ITERS"], "Unexpected iteration limit")
        prior_limit=grt_read.LIMIT in log[:begin.start()]
        if re.search(r"Global routing runtime = "+grt_read.CLOCK+r"\s*$",text,re.M):
            item = grt_read.log_metrics(text,profile,prior_limit=prior_limit)
            out.append(dict(complete=True,seconds=item["router_seconds"],rounds=item["rounds"],
                            relaxed=len(item["relaxed"]),nets=len(set(item["relaxed"])),
                            metal3=item["layers"]["Metal3"],total=item["layers"]["Total"]["overflow"],
                            **{k:item[k] for k in ("iteration_messages",) if k in item}))
            continue
        require(i+1==len(starts), "Truncated earlier call")
        rounds = []
        for count,limit in re.findall(r"Start extra iteration (\d+)/(\d+)\s*$",text,re.M):
            count = int(count)
            if count==1:
                rounds.append(0)
            require(rounds and count==rounds[-1]+1 and count<=int(limit)==cap,
                    "Incomplete sequence of iteration starts")
            rounds[-1]=count
        names = re.findall(r"Disabled NDR \(to reduce congestion\) for net: (\S+)",text)
        require(not names or expected["CTS_APPLY_NDR"]!="none","Spacing change with no rule")
        # Capacity, demand, peak, and total cannot be reconstructed from the
        # resource table near the start. Only the FINAL congestion table counts.
        out.append(dict(complete=False,seconds=None,rounds=rounds,relaxed=len(names),
                        nets=len(set(names)),metal3=None,total=None,
                        **grt_read.iteration_visibility(text,rounds,cap,prior_limit=prior_limit)))
    return out


def read(reports, diagnostics):
    base = one(reports,"stage.txt").parent
    info = explore.inspect_reports(base)
    require(info["variant"]=="e1" and info["requested"]==49 and info["toolchain"]==dev4.identify(),
            "Expected E1 dev4 at 49 percent")
    require(info["tool_exit"]!=0, "Use the full reader for a normal exit")
    raw, cfg = [load(base/k) for k in ("config_merged.json","resolved.json")]
    dev4.validate(raw,classify=True)
    dev4.validate(cfg,resolved=True,classify=True)
    profile = grt_profile.identify(raw)
    require(grt_profile.identify(cfg,resolved=True)==profile and cfg["PL_TARGET_DENSITY_PCT"]==49,
            "Different router setting")
    flow = one(diagnostics,"chip/flow.log")
    require(digest(flow)==digest(base/"flow.log"),"Different flow log")
    root = flow.parent/"runs/wokwi"
    cts = grt_read.step(root,"cts")/"openroad-cts.log"
    actual = grt_read.match(r"^\+ clock_tree_synthesis .*-apply_ndr (\S+)",cts.read_text(),"CTS rule")
    require(actual==cfg["CTS_APPLY_NDR"],"Different clock rule")
    data = {}
    for name,budget in (("globalrouting",1),("resizertimingpostgrt",2)):
        files=list(root.glob(f"*-openroad-{name}/openroad-{name}.log"))
        if not files:
            continue
        log, = files
        record = base/log.parent.name
        calls = scan(log.read_text(),profile)
        require(len(calls)<=budget, "Extra global route call")
        elapsed=None
        if (record/"runtime.txt").is_file() and (record/"state_out.json").is_file():
            require(len(calls)==budget and all(c["complete"] for c in calls),"Incomplete log")
            elapsed = grt_read.seconds((record/"runtime.txt").read_text())
            require(elapsed+budget>=sum(c["seconds"] for c in calls),"Calls exceed step duration")
        data[name]=dict(log_sha256=digest(log),step_seconds=elapsed,calls=calls)
    require("globalrouting" in data, "No global router log")
    return dict(scope="Stopped route only",profile=profile,version=dev4.VERSION,
                pdk=info["toolchain"]["pdk"],source=info["source"],requested=info["requested"],
                last_step=info["last_step"],tool_exit=info["tool_exit"],
                flow_sha256=digest(flow),steps=data)


def extract(rows, cache, scratch, fetch):
    entries=archives.validate(rows)
    names=["d3-e1-49-"+k for k in ("reports","diagnostics")]
    require(set(entries)==set(names) and all(entries[k]["name"]==k for k in names),
            "Expected one report and one diagnostic archive")
    require(len({(item["run"],item["head"]) for item in rows})==1,"Different archive runs")
    with TemporaryDirectory(dir=scratch) as tmp:
        output=Path(tmp)/"unpacked"
        archives.restore(rows,output,[],cache,fetch)
        record=read(*(output/k for k in names))
    return dict(archives=rows,**record)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path)
    p.add_argument("--cache",type=Path,default=Path.cwd())
    p.add_argument("--scratch",type=Path)
    p.add_argument("--fetch",action="store_true")
    args=p.parse_args()
    print(json.dumps(extract(load(args.manifest),args.cache,args.scratch,args.fetch),
                     indent=2,allow_nan=False))
