# SPDX-License-Identifier: Apache-2.0
"""Estimate extra hold margin on a captured resize output. No placement or routing."""
from argparse import ArgumentParser
from decimal import Decimal
import gzip
import json
import math
from pathlib import Path
import re

import dev4
import placement
from reopen import archives
from restore import digest, load, one, require
from routing import budget, mid, repair_cells

NAMES = ("d3-e1-49-reports","d3-placement-e1-49","d3-e1-49-capture")
ALLOWED = {"groups8-m1-s7","groups8-s7"}
SETUP = "GRT_RESIZER_SETUP_SLACK_MARGIN"
HOLD = "GRT_RESIZER_HOLD_SLACK_MARGIN"


def records(rows):
    require(set(archives.validate(rows))==set(NAMES) and all(v["name"]==v["folder"] for v in rows),
            "Expected placement, reports and the repair input")
    require(len({(v["run"],v["head"]) for v in rows})==1,"Mixed placement inputs")
    return rows


def inputs(work, extracted):
    reports, placed, checkpoint = (extracted/k for k in NAMES)
    base = one(reports,"stage.txt").parent
    stamp = placement.verify(base,placed)
    require(stamp["profile"] in ALLOWED,"Expected the seven-sink control")
    for name in ("source.sha256","config_merged.json","stage.txt","flow-inputs.json","toolchain.json"):
        require(digest(base/name)==digest(work/"evidence"/name),"Rebuild mismatch "+name)
    require(load(base/"flow-inputs.json")==dev4.fingerprint(work/"chip"),"Different timing reader")
    cfg = mid.read(base/"resolved.json")
    require(cfg["CLOCK_PERIOD"] == Decimal("20.833333") and cfg["RUN_POST_GRT_RESIZER_TIMING"]
            and cfg[SETUP]==Decimal("1.2") and cfg[HOLD]==Decimal("0.25")
            and not cfg["GRT_RESIZER_ALLOW_SETUP_VIOS"] and not cfg["GRT_RESIZER_FIX_HOLD_FIRST"]
            and cfg["STA_CORNERS"]==list(mid.CORNERS) and cfg["PNR_CORNERS"] is None
            and Path(cfg["PDK_ROOT"])==work/"pdks"/mid.PDK, "Unexpected resizer inputs")
    require(dev4.kit(Path(cfg["PDK_ROOT"]))==load(work/"evidence/kit.json"),"Wrong kit")
    prior, = base.glob("*-openroad-resizertimingpostgrt/state_out.json")
    project, = base.glob("*-project-repairrouting/state_in.json")
    source, dest = load(prior), load(project)
    keys = ("odb","sdc","nl","pnl","def")
    require(all(source[k]==dest[k] for k in keys) and not dest.get("spef"),"Different design views")
    odb = checkpoint/"before.odb"
    sha = load(base/"repair.json")["state_in"]
    require(digest(odb)==sha["odb"] and stamp["views"]["sdc"]==sha["sdc"],"Stale database or constraints")
    require(Path(source["sdc"]).name==cfg["DESIGN_NAME"]+".sdc","Unexpected SDC name")
    return stamp["profile"],cfg,odb,sha


def sample(log, label):
    begin,end = "Window begin "+label+"\n","Window end "+label+"\n"
    require(log.count(begin)==log.count(end)==1,"Missing or duplicate window")
    data = log.split(begin)[1].split(end)[0]
    (setup,hold), = re.findall(r"^Slacks (\S+) (\S+)$",data,re.M)
    result = {}
    for kind,minimum in (("max",setup),("min",hold)):
        entries = re.findall("^Limit "+kind+r" (\S+) (\S+)$",data,re.M)
        values = [float(t) for _,t in entries]
        require(len(entries)==len(dict(entries))==4000 and
                sum(p.endswith("/RESET_B") for p,_ in entries)==2000 and
                all(map(math.isfinite,values)) and min(values)==float(minimum),"Incomplete timing sample")
        result[kind] = min(values)
        if kind=="min":
            for ns in (.15,.25,.30,.35):
                result["under_%.2f"%ns] = sum(t<ns for t in values)
    counts, = re.findall(r"^Cells (.+)$",data,re.M)
    items = counts.split()
    require(len(items)==2*len(set(items[::2])),"Duplicate cell type")
    cells = {k:int(v) for k,v in zip(items[::2],items[1::2])}
    result.update(cells=sum(cells.values()),delays=cells[repair_cells.HOLD])
    values, = re.findall(r"^Electrical (\d+) (\d+) (\d+)$",data,re.M)
    result["fanout_cap_slew"] = list(map(int,values))
    result["window_sha256"] = mid.digest(data.encode())
    return result


def libraries(log):
    table = json.loads(mid.raw(budget.HERE/"e1-49-after-clustering.json"))
    reads = re.findall(r"Reading timing library for the '([^']+)' corner at '([^']+)'",log)
    require(len(reads)==9 and
            re.findall(r"^Reading timing models for corner (\S+)…$",log,re.M)==list(mid.CORNERS),
            "Expected all three timing corners")
    for corner in mid.CORNERS:
        known = [r["libraries"] for r in table["rows"] if r["corner"]==corner]
        got = {Path(p).name:digest(Path(p)) for c,p in reads if c==corner}
        require(known and len(got)==3 and all(r==got for r in known),"Different timing libraries")


def run(work,extracted,out):
    from librelane.common import get_script_dir
    from librelane.common.toolbox import Toolbox
    from librelane.config import Config
    from librelane.state import State
    from librelane.steps import OpenROAD

    profile,cfg,odb,sha = inputs(work,extracted)
    control = gzip.decompress((budget.HERE/(budget.TAG+"budget-3.2.log.gz")).read_bytes()).decode()
    native = Path(get_script_dir())/"openroad"/"rsz_timing_postgrt.tcl"
    script = out/"query.tcl"
    require(not script.exists(),"Choose a fresh directory")
    script.write_text(budget.commands(native.read_text(),"3.2"))

    class Estimate(OpenROAD.ResizerTimingPostGRT):
        id = "Mimic.EstimateMargin"
        name = "Estimate hold margin on saved guides"
        outputs = []

        def get_script_path(self):
            return str(script)

    settings = {v.name:cfg[v.name] for v in Estimate.get_all_config_variables()}
    baseline = None
    for margin in ("0.25","0.35"):
        folder = out/margin
        folder.mkdir()
        options = settings | {SETUP:Decimal("3.2"),HOLD:Decimal(margin)}
        config,_ = Config.load(config_in=options, flow_config_vars=Estimate.get_all_config_variables(),
                               design_dir=cfg["DESIGN_DIR"], pdk_root=cfg["PDK_ROOT"], _load_pdk_configs=False)
        initial = State.loads(json.dumps(dict(odb=str(odb),metrics={})))
        step = Estimate(config=config,state_in=initial)
        step.start(toolbox=Toolbox(str(folder/"tmp")),step_dir=str(folder/"measure"))
        target = folder/"measure"
        actual = mid.read(target/"config.json")
        require(actual==dict(options,meta=dict(librelane_version=mid.VERSION,step=Estimate.id)),
                "Different configuration in the timing process")
        for part in ("state_in.json","state_out.json"):
            require(load(target/part)["odb"]==str(odb) and digest(odb)==sha["odb"],"Changed database")
        log = (target/"mimic-estimatemargin.log").read_text()
        libraries(log)
        require(f"Reading OpenROAD database at '{odb}'" in log and
                f"Reading design constraints file at '{cfg['FALLBACK_SDC']}'" in log,"Changed inputs")
        initial = sample(log,"before")
        final = sample(log,"after")
        if profile=="groups8-m1-s7":
            require(initial==sample(control,"before"),"Does not reproduce archived guide estimates")
            if margin=="0.25":
                require(final==sample(control,"after"),"Does not reproduce archived resizing")
        if baseline is None:
            baseline = initial
        require(initial==baseline,"Unequal starting timing")
        raw = log[log.index("Window begin before\n"):].encode()
        (out/(margin+".log.gz")).write_bytes(gzip.compress(raw,mtime=0))
        lef, = cfg["CELL_LEFS"]
        area = budget.sites(raw,repair_cells.sizes(Path(lef))) * repair_cells.SITE
        result = dict(scope="Guide estimate only",profile=profile,odb=sha["odb"],
                      setup_target_ns=3.2,hold_target_ns=float(margin),
                      before=initial,after=final,added_area_um2=str(area),log_sha256=mid.digest(raw))
        print("ESTIMATE",json.dumps(result,allow_nan=False),flush=True)
        (out/(margin+".json")).write_text(json.dumps(result,indent=2)+"\n")
    require(digest(script)==budget.QUERIES["3.2"] and inputs(work,extracted)[-1]==sha,
            "Changed commands or saved views")


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("extracted",type=Path)
    p.add_argument("--fetch",type=Path)
    p.add_argument("--work",type=Path)
    p.add_argument("--out",type=Path)
    a = p.parse_args()
    if a.fetch:
        rows = records(load(a.fetch))
        archives.restore(rows,a.extracted,[],Path.cwd(),True)
        print(placement.describe(one(a.extracted/NAMES[0],"stage.txt").parent)[1]["profile"])
    else:
        run(a.work.resolve(),a.extracted.resolve(),a.out.resolve())
