# SPDX-License-Identifier: Apache-2.0
"""Compare actual OpenDB types and loads with three STA readings of the same saved design."""
from argparse import ArgumentParser
from collections import Counter
import gzip
import json
import math
import re
from pathlib import Path
import subprocess
import sys

import clock_compare
import guide_margin
from restore import digest, load, require
from routing import budget, mid
import strength_setup


def inventory(text):
    nets = {}
    for line in text.splitlines():
        kind, name, count, diodes = line.split("\t")
        require(kind in ("CLOCK","SIGNAL") and name and name not in nets,
                "Duplicate net or unexpected type")
        require(0 <= int(diodes) <= int(count), "Invalid load counts")
        nets[name] = (kind,int(count),int(diodes))
    require(nets["clk"][0]=="CLOCK" and {k for k,n,d in nets.values()}=={"CLOCK","SIGNAL"},
            "Missing clock or signal network")
    return nets


def summary(nets, hits, pins, diodes, metrics):
    limits = {(kind,pin) for kind,pin,limit,actual in hits}
    require(len(limits)==len(hits), "Repeated electrical result")
    found = []
    for kind, pin, limit, actual in hits:
        net = pins.get(pin,pin)
        category, count, n = nets[net]
        require(n==diodes[net], "Antenna count differs from netlist")
        if kind=="fanout":
            require(actual==count and actual>limit==8, "Wrong load count or limit")
            found.append(net)
    require(sorted(found)==sorted(k for k,(_,n,_) in nets.items() if n>8),
            "OpenDB and STA disagree on the overloaded nets")
    bins = Counter(k for k,p in limits)
    for k in ("cap","slew","fanout"):
        require(bins[k]==metrics["design__max_"+k+"_violation__count"], "Different count for "+k)
    return [(kind,pin,pins.get(pin,pin),*nets[pins.get(pin,pin)],limit,actual)
            for kind,pin,limit,actual in hits]


def count(nets):
    out = {}
    for kind in ("CLOCK","SIGNAL"):
        values = [(n,d) for t,n,d in nets.values() if t==kind]
        out[kind] = dict(total=len(values), maximum=max(n for n,d in values),
                         diodes=sum(d for n,d in values), eight=sum(n==8 for n,d in values),
                         over=sum(n>8 for n,d in values))
    return out


def scan(db, out):
    path = out/"audit.tcl"
    nl = out/"driver.nl.v"
    listing = out/"nets.tsv"
    code = (Path(__file__).parent/"routing/saved_types.tcl").read_text()
    q = strength_setup.quote
    path.write_text("read_db "+q(db)+"\nwrite_verilog "+q(nl)+"\nset out [open "+q(listing)+" {WRONLY CREAT EXCL}]\n"+code)
    subprocess.run(["openroad","-no_splash","-no_init","-exit",str(path)],check=True)
    table = listing.read_bytes()
    (out/"nets.tsv.gz").write_bytes(gzip.compress(table,mtime=0))
    return inventory(table.decode()), nl


def measure(cfg,corner,out,views):
    from librelane.common.toolbox import Toolbox
    from librelane.config import Config
    from librelane.state import State
    from librelane.steps import OpenROAD
    cls = OpenROAD.STAMidPNR
    args = {v.name:cfg[v.name] for v in cls.get_all_config_variables()}
    require(args["STA_EXTRA_CORNER_TCL_FILE"] is None, "Unexpected STA hook")
    args.update(DEFAULT_CORNER=corner,STA_EXTRA_CORNER_TCL_FILE=str(budget.HERE/"properties.tcl"))
    conf,_ = Config.load(config_in=args, flow_config_vars=cls.get_all_config_variables(),
                         design_dir=cfg["DESIGN_DIR"], pdk_root=cfg["PDK_ROOT"], _load_pdk_configs=False)
    state = State.loads(json.dumps(dict(views,metrics={})))
    step = cls(config=conf,state_in=state)
    folder = out/corner
    folder.mkdir()
    step.start(toolbox=Toolbox(str(folder/"tmp")), step_dir=str(folder/"sta"))
    require(mid.read(folder/"sta/config.json")==dict(args,meta=mid.STEP), "Changed STA settings")
    return mid.collect(folder)


def saved_timing(reports, corner, metrics):
    """Validate both serializations against their shared full-precision source."""
    observed = {}
    for arc, mode in mid.TIMING:
        for kind, name in (("skew","clock__skew__worst_"+arc),("ws","timing__"+arc+"__ws")):
            raw = reports[kind+"."+mode+".rpt"]
            header = "Writing metric "+name+"__corner:"+corner+": "
            lines = [s for s in raw.splitlines() if s.startswith("Writing metric ")]
            require(len(lines)==1 and lines[0].startswith(header), "Wrong corner or missing metric")
            value = float(lines[0][len(header):])
            require(math.isfinite(value) and float(format(value,".6g"))==metrics[name],
                    "Guide JSON differs from metric")
            if kind=="skew":
                result = clock_compare.parse_skew(raw,corner,arc)
                require(abs(result["skew"]-value)<=0.00000051, "Skew report differs")
            else:
                rows = re.findall("^"+re.escape(corner)+r": (\S+)$",raw,re.M)
                require("Worst Slack ("+arc.title()+")" in raw and len(rows)==1
                        and float(rows[0])==value, "Slack report differs")
            observed[name] = value
    return observed


def run(work, data, out):
    profile,cfg,odb,hashes = guide_margin.inputs(work,data)
    sys.path.insert(0,str(work/"chip"))
    from verif.layout import electrical
    nets, nl = scan(odb,out)
    require(digest(nl)==hashes["nl"],"Export does not reproduce the archived netlist")
    pins, diodes = electrical.connections(nl.read_text())
    sdc = data/guide_margin.NAMES[1]/(cfg["DESIGN_NAME"]+".sdc")
    views = dict(odb=str(odb),nl=str(nl),sdc=str(sdc))
    expected = json.loads(mid.raw(budget.HERE/"e1-49-after-clustering.json"))["rows"]
    report = dict(scope="Guide estimates only",profile=profile,source=hashes,counts=count(nets),corners={})
    options = list((data/guide_margin.NAMES[0]).rglob("repairs.json"))
    if options:
        plan, = options
        report["proposal"] = {n:nets.get(n) for n in load(plan)["MIMIC_REPAIR_NETS"]}
    print("DATABASE",json.dumps(report),flush=True)
    rows = []
    for corner in mid.CORNERS:
        row = measure(cfg,corner,out,views)
        require(row["views"]=={k:hashes[k] for k in views} and row["sdc"]==strength_setup.SDC,
                "Different timing inputs")
        require(row["query"].startswith("Routing query: 1 1\nClock query: clk 0 1\n")
                and not row["reports"]["unpropagated"], "Unexpected clock propagation")
        prior = [r for r in expected if r["corner"]==corner]
        require(prior and all(row["libraries"]==r["libraries"] for r in prior),
                "Different corner libraries")
        if profile=="groups8-m1-s7":
            ref, = [r for r in prior if r["views"]==row["views"]]
            for key in ("metrics","paths","unloaded","reports"):
                require(ref[key]==row[key],"Different control "+key)
        metrics = row["metrics"]
        hits = list(electrical.failures(row["reports"]["electrical"]))
        findings = summary(nets,hits,pins,diodes,metrics)
        raw = saved_timing(row["reports"],corner,metrics)
        report["corners"][corner] = dict(metrics=metrics,findings=findings,full_precision=raw,
                                          short=sum(t<.15 for t,_ in row["paths"]["min"].values()))
        rows.append(row)
    require(guide_margin.inputs(work,data)[-1]==hashes, "Changed archived views")
    (out/"clocks.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    (out/"readings.json.gz").write_bytes(gzip.compress(json.dumps(rows,sort_keys=True).encode(),mtime=0))
    print("SAVED CLOCKS",json.dumps(report,allow_nan=False),flush=True)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("work","data","out"):
        p.add_argument(k,type=Path)
    args = p.parse_args()
    run(args.work.resolve(),args.data.resolve(),args.out.resolve())
