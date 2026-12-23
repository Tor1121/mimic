# SPDX-License-Identifier: Apache-2.0
"""Replay E1's failed seven-sink Metal1 run. Never generates a qualification record."""
from argparse import ArgumentParser
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import clock_compare
import dev4
import grid
import macro_feedback as mf
import power
from reopen import archives
from restore import digest, load, require

HERE = Path(__file__).resolve().parent
PREFIX = "d3-e1-49-"
TAG = "e1-49-hosted-groups8-m1-s7"
RUN = 51417143192
TOP = ("config_merged.json", "resolved.json", "flow-inputs.json", "image.txt", "toolchain.json",
       "router-inputs.json", "stage.txt", "variant.txt", "timed-hashes.json", "repair.json",
       "final-hashes.json", "exit.code", "selection.txt", "start", "end")
STEPS = ("project-extendpowerstripes", grid.STEP, "checker-powergridviolations",
         "odb-applydeftemplate", "mimic-seedgroups", "openroad-globalplacement",
         "project-repairrouting", "openroad-detailedrouting", "openroad-checkantennas-1",
         "checker-trdrc", "openroad-rcx", "openroad-stapostpnr", "openroad-irdropreport",
         "magic-drc", "magic-spiceextraction", "checker-illegaloverlap", "netgen-lvs")
NAMES = {"state_in.json", "state_out.json", "runtime.txt", "positions.json", "mimic-seedgroups.log",
         "mimic-checkpowergrid.log", "VPWR-grid-errors.rpt", "VGND-grid-errors.rpt",
         "openroad-globalplacement.log", "trial-metrics.json", "repairs.json",
         "mimic-splitlongnets.log", "skew.max.rpt", "skew.min.rpt", "ws.max.rpt",
         "ws.min.rpt", "irdrop.rpt", "drc.magic.rpt", "feedback.txt", "cif_scale.txt",
         "lvs.netgen.json", "lvs.netgen.rpt", "netgen-lvs.log"}


def select(base):
    paths = [base/f for f in TOP]
    for name in STEPS:
        paths.extend(p for p in power.step(base,name).rglob("*") if p.name in NAMES)
    return {p.relative_to(base).as_posix():p for p in sorted(paths)}


def check_source(base):
    row = clock_compare.read(base)
    require(row["profile"] == "groups8-m1-s7" and (base/"exit.code").read_text().strip()=="1"
            and not load(base/"final-hashes.json"), "Expected the failed 49% Metal1 trial")
    require((base/"selection.txt").read_text().split()==[dev4.VERSION,dev4.identify()["pdk"]],
            "Different PDK selection")
    return clock_compare.public(row)


def check_raw(report, raw):
    """Read the text failure independently and reproduce the parser stop without sanitizing it."""
    def pair(what):
        key = "Number of "+what+": "
        matches = re.findall(r"^"+key+r"(\d+)[ *A-Za-z]*\|"+key+r"(\d+)[ *A-Za-z]*$",report,re.M)
        require(matches, "Missing Netgen counts")
        return [int(x) for x in matches[-1]]
    result, = re.findall(r"^Final result: (.+)$",report,re.M)
    devices, nets = pair("devices"), pair("nets")
    require(result=="Top level cell failed pin matching." and nets[0]!=nets[1],
            "Not the archived top-level failure")
    try:
        json.loads(raw)
    except json.JSONDecodeError as exc:
        require(exc.msg==r"Invalid \escape" and raw.startswith(r"\VDD!", exc.pos),
                "Different parser stop")
        return dict(devices=devices,nets=nets,final=result,parser=str(exc))
    raise ValueError("Expected an invalid Netgen escape")


def check_power(base, timed):
    step = lambda name: power.step(base,name)
    stripe = power.output(step("project-extendpowerstripes"))
    pdn = step(grid.STEP)
    require(stripe==load(pdn/"state_in.json"),"Wrong post-stripe grid input")
    rails = grid.check_grid(pdn, fresh=False)
    power.zero(power.output(step("checker-powergridviolations"))["metrics"],dev4.GRID)
    ir = step("openroad-irdropreport")
    require(timed==load(ir/"state_in.json"),"IR report used another timing state")
    text = (ir/"irdrop.rpt").read_text()
    drops = {}
    for block in text.split("+ analyze_power_grid -net ")[1:]:
        net = block.split()[0]
        require(net in grid.NETS and net not in drops, "Missing or duplicate rail")
        grid.rail(block,net)
        value, = re.findall(r"^Worstcase IR drop:\s+([\de.+-]+) V\s*$",block,re.M)
        drops[net] = float(Decimal(value)*1000)
    require(set(drops)==set(grid.NETS) and
            abs(1000*power.output(ir)["metrics"]["ir__drop__worst"]-max(drops.values()))<1e-8,
            "Incomplete or inconsistent IR report")
    return dict(grid=rails,drop_mv=drops)


def read(base, pre):
    """The restored input predates the repair. It cannot stand in for the missing final DEF."""
    row = check_source(base)
    step = lambda name: power.step(base,name)
    src = load(base/"repair.json")["state_in"]
    timed = power.output(step("openroad-stapostpnr"))
    m = timed["metrics"]
    require(src["def"]==digest(pre) and src["def"]!=row["views_sha256"]["def"],"Wrong pre-repair DEF")
    require(row["drc"]==0, "Different router marker count")
    for key in ("antenna__violating__nets","antenna__violating__pins"):
        power.zero(power.output(step("openroad-checkantennas-1"))["metrics"],key)
        power.zero(m,key)
    plan = step("project-repairrouting")
    trials = clock_compare.corner_metrics(load(plan/"trial-metrics.json"))
    repairs = load(plan/"repairs.json")
    nets, cells = repairs["MIMIC_REPAIR_NETS"], repairs["MIMIC_REPAIR_SIZES"]
    require(nets and len(nets)==len(set(nets)) and not any(x.startswith("clk") for x in nets)
            and not repairs["MIMIC_HOLD_PINS"] and len(cells)%3==0
            and len(set(cells[::3]))==len(cells)//3, "Unexpected repair plan")
    extract = step("magic-spiceextraction")
    lvs = step("netgen-lvs")
    out = power.output(extract)
    require(out["spice"] and load(lvs/"state_in.json")["spice"]==out["spice"]
            and not (lvs/"state_out.json").exists(), "Unexpected Netgen handover")
    require(load(extract/"state_in.json")["def"]==timed["def"] and
            Decimal((extract/"cif_scale.txt").read_text().strip())==Decimal("0.005"),
            "Wrong extraction input or scale")
    review = mf.inspect(mf.ORIGINAL,pre,extract/"feedback.txt",out["metrics"][mf.METRIC])
    require(review["entries"]==power.output(step("checker-illegaloverlap"))["metrics"][mf.METRIC],
            "Mismatch in feedback count")
    drc = step("magic-drc")/"reports/drc.magic.rpt"
    check = subprocess.run([sys.executable,"-B",mf.ORIGINAL/"macro_supply.py","drc",pre,drc,
                            mf.ORIGINAL/mf.MAP],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    require(check.returncode==1 and "FAIL: outside every macro:" in check.stdout, "Missing DRC failure")
    total,rules,inside,outside = map(int,re.findall(
        r"Magic's report: (\d+) boxes under (\d+) rules, (\d+) inside a macro's outline, (\d+) outside",
        check.stdout)[0])
    counts = {rule:int(n) for n,rule in re.findall(r"^ +(\d+)  (.+)$",check.stdout,re.M)}
    require(len(counts)==rules and sum(counts.values())==total==inside+outside
            and total==out["metrics"]["magic__drc_error__count"], "Inconsistent Magic count")
    failure = check_raw((lvs/"reports/lvs.netgen.rpt").read_text(),(lvs/"reports/lvs.netgen.json").read_text())
    return dict(scope="Failed route only. Geometry checked against its pre-repair DEF.",
                timing=row,trial=trials,groups=power.group_placement(base),power=check_power(base,timed),
                metrics={k:m[k] for k in ("design__instance__count__stdcell","design__instance__area__stdcell",
                                         "power__total","route__wirelength","antenna__violating__pins",
                                         "antenna__violating__nets")},
                repair=dict(signals=len(nets),sizes=len(cells)//3,holds=0),
                overlaps_before=review,magic=dict(total=total,inside=inside,outside=outside,counts=counts),
                lvs=failure,sha256={k:digest(p) for k,p in select(base).items()}),check.stdout


def pack(rows,cache,pre,folder):
    require(len(rows)==4 and {r["name"] for r in rows}=={PREFIX+x for x in
            ("reports","diagnostics","paths","capture")} and {r["run"] for r in rows}=={RUN},
            "Expected one set of four original archives")
    with TemporaryDirectory() as name:
        work = Path(name)/"run"
        archives.restore(rows,work,[PREFIX+"reports",PREFIX+"capture"],cache,False)
        base = work/(PREFIX+"reports")/"evidence"
        require(digest(work/(PREFIX+"capture")/"before.odb")==load(base/"repair.json")["state_in"]["odb"],
                "Different captured database")
        result,log = read(base,pre)
        geometry = runpy.run_path(str(HERE/"feedback_cases/cases.py"))["projection"](pre)
        require(geometry==(HERE/"feedback_cases/geometry.def").read_text(), "Other SRAM geometry")
        result.update(archives=rows,projection=sha256(geometry.encode()).hexdigest())
        folder.mkdir()
        with ZipFile(folder/(TAG+"-failure.zip"),"x") as z:
            for key,p in select(base).items():
                z.writestr(ZipInfo(key),p.read_bytes(),compress_type=ZIP_DEFLATED,compresslevel=8)
        (folder/(TAG+"-outside.log")).write_text(log)
        (folder/(TAG+"-failure.json")).write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    return result


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path)
    p.add_argument("late",type=Path)
    p.add_argument("cache",type=Path)
    p.add_argument("before",type=Path)
    p.add_argument("dest",type=Path)
    a = p.parse_args()
    summary = pack(load(a.manifest)+load(a.late),a.cache,a.before,a.dest)
    print(summary["lvs"],summary["magic"]["outside"],summary["power"])
