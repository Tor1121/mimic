# SPDX-License-Identifier: Apache-2.0
"""Timing of the initial detailed pass only. Never a candidate or final route."""
from argparse import ArgumentParser
from hashlib import sha256
import gzip
import json
from pathlib import Path

import clock_compare as clocks
import clock_local as local
import grt_read
from probe_first import check_config, SCRIPT
from restore import digest, load, require
from routing import iterations, marker_grid


SERIES = ("mimic-exportfirst", "odb-removeroutingobstructions", "openroad-checkantennas",
          "odb-reportdisconnectedpins", "odb-reportwirelength", "openroad-fillinsertion",
          "odb-cellfrequencytables", "openroad-rcx", "openroad-stapostpnr")


def markers(log, raw):
    runs = iterations.read(log)
    require(runs and "count" in runs[0][-1], "Unfinished first pass")
    first = runs[0]
    require(first[-1]["count"] == 0 or first[-1]["iteration"] >= 59,
            "Stopped before the original routing budget")
    grid, items = marker_grid.compare(raw,first[-1])
    require(items is not None and grid["status"] == "matched", "Incomplete first-pass marker file")
    return dict(iterations=iterations.totals(first), grid=grid)


def saved(archive, inputs, project, variant):
    manifest = load(archive/"capture.json")
    names = {"odb","drc","config","state","commands","guides","resolved"}
    require(manifest["drt_script"]==SCRIPT and manifest["variant"]==variant and
            manifest["files"].keys()==names, "Other native capture")
    for name, row in manifest["files"].items():
        require((inputs/name).stat().st_size==row["bytes"] and digest(inputs/name)==row["sha256"],
                "Changed extraction input "+name)
        with gzip.open(archive/(name+".gz"),"rb") as f:
            h=sha256()
            for b in iter(lambda:f.read(1<<20), b""):
                h.update(b)
            require(h.hexdigest()==row["sha256"], "Changed original "+name)
    cfg=load(inputs/"resolved")
    check_config(cfg,load(inputs/"config"),variant)
    require(cfg==load(project.parent/"resolved.json"),"Changed native configuration")
    drt=Path(manifest["files"]["state"]["source"]).parent
    require(drt.name=="01-openroad-detailedrouting" and drt.parents[3]==project and
            drt.parent.name=="wokwi" and drt.parent.parent.name=="runs",
            "Wrong native routing step")
    for kind in ("drc","odb"):
        require(Path(manifest["files"][kind]["source"])==
                drt/"drt-run-0"/(cfg["DESIGN_NAME"]+"."+kind), "Other antenna repair pass")
    guides=project/"guides"
    grt_read.handover(project/"state_in.json",guides/"state_in.json")
    require(load(guides/"state_out.json")==load(inputs/"state")==load(inputs/"guides"),
            "Changed input to native detailed route")
    return grt_read.state(guides/"state_out.json")


def read(work, variant, trial):
    source, project=local.origin(work,variant,probe=True)
    post=project.parent
    inputs=trial/"input"
    archive=post.with_name(post.name+".first")
    before=saved(archive,inputs,project,variant)
    first=markers(post.with_suffix(".log").read_text(), (inputs/"drc").read_bytes())
    prior=load(inputs/"state")|dict(odb=str(inputs/"odb"))
    native=load(project/"config.json")
    folders=[]
    for i,step in enumerate(SERIES,1):
        folder=trial/f"{i:02}-{step}"
        folders.append(folder)
        require(load(folder/"state_in.json")==prior, "Different input at "+step)
        cfg=load(folder/"config.json")
        require(all(v==native[k] for k,v in cfg.items() if k!="meta"),
                "Different configuration for "+step)
        prior=load(folder/"state_out.json")
    exported=(folders[0]/"mimic-exportfirst.log").read_text()
    wires={k:int(grt_read.match("^First pass "+k+r" wires ([1-9]\d*)\s*$",exported,k))
           for k in ("CLOCK","SIGNAL")}
    results,entry,final=clocks.timing_reports(trial)
    count=first["grid"]["count"]
    for row in (entry,final):
        if "route__drc_errors" in row:
            require(row["route__drc_errors"]==count,"Different reported marker count")
    ant=load(folders[2]/"state_out.json")["metrics"]
    antenna={k:ant["antenna__violating__"+k] for k in ("pins","nets")}
    require(all(type(v) is int and v>=0 for v in antenna.values()),"Missing antenna count")
    views={k:digest(Path(prior[k])) for k in ("nl","sdc","def","odb")}
    views["spef"]=digest(Path(prior["spef"]["nom_*"]))
    return dict(**source, **results, **first, first_sha256=digest(inputs/"odb"),
                first_markers_sha256=digest(inputs/"drc"), probe_inputs_sha256=before,
                views_sha256=views, wires=wires, drc=count, antenna=antenna)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path,help="Local 49% work directory")
    p.add_argument("ordinary",type=Path,help="Independent extraction of ndr-none drt-run-0")
    p.add_argument("--default",type=Path,help="Matching half-spacing extraction of drt-run-0")
    a=p.parse_args()
    after=read(a.work.resolve(),"ndr-none",a.ordinary.resolve())
    out=dict(scope="First detailed pass before antenna repair, diagnostic only",
             trial=clocks.public(after))
    if a.default:
        before=read(a.work.resolve(),"original",a.default.resolve())
        out.update(reference=clocks.public(before),comparison=clocks.compare(before,after))
    print(json.dumps(out,indent=2,allow_nan=False))
