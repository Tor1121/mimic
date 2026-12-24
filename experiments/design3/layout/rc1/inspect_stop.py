# SPDX-License-Identifier: Apache-2.0
"""Recover the initial global route and exact location of the rc1 stop from two ZIPs."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import rc1.inputs as inputs
from rc1.record import read
from reopen import archives
from restore import digest, load, require


def files(partial):
    history = load(partial/"views.json")
    found = {k:partial/k/Path(r["file"]).name for k,r in history.items()}
    require(set(found)=={"odb","nl","def","pnl","sdc"}, "Different partial view list")
    for k,path in found.items():
        require(digest(path)==history[k]["sha256"], "Different saved "+k)
    return found


def inspect(src):
    base = src/"reports"/"evidence"
    partial = src/"partial"
    log = base/"flow.log"
    require(digest(log)==digest(src/"reports"/"chip"/"flow.log"),"Log copies disagree")
    lines = log.read_text(errors="replace").splitlines()
    print("ERRORS",json.dumps([l.strip() for l in lines if "DRT-0218" in l or
                                  ("_16068_" in l and len(l)<230)][-10:]))
    print("VERSION",json.dumps([l.strip() for l in lines if "OpenROAD v" in l][:2]))
    print("GRID LOG",json.dumps([l.strip() for l in lines if "Cut 16 empty" in l or
                                "All shapes on net" in l][:8]))
    print("PLACEMENT",json.dumps([l.strip() for l in lines if "Placement target density:" in l]))
    print("VIEWS",json.dumps(load(partial/"views.json")))
    require(any("DRT-0218" in l for l in lines) and any("_16068_" in l for l in lines),
            "Expected the disconnected guide error")
    report = read(base)
    require(report==load(base/"rc1.json")==load(HERE/"stopped.json"),"Changed run measurements")
    require(report["exit.code"]=="2" and not {"before","after","outer_drt","plan"} & report.keys()
            and load(base/"final-hashes.json")=={}, "Expected a stopped probe without final views")
    require((base/"flow-revision").read_text().strip()==inputs.BASIS and
            (base/"stage.txt").read_text().split()[-1]==inputs.SOURCE and
            (base/"selection.txt").read_text().strip()==inputs.VERSION+" "+inputs.KIT,
            "Wrong circuit, flow or kit")
    views = files(partial)
    step, = base.glob("*-project-repairrouting/state_in.json")
    require(not (step.parent/"state_out.json").exists(),"Unexpected repair return")
    before = load(step)
    for k in views:
        expected = before[k].split("/runs/wokwi/")[-1]
        require(expected==load(partial/"views.json")[k]["file"], "Wrong repair input "+k)
    for l in views["nl"].read_text().splitlines():
        if "_16068_" in l:
            print("NETLIST",l.strip()[:400])
    for l in views["def"].read_text().splitlines():
        if "_16068_" in l:
            print("DEF",l.strip()[:400])
    for path in sorted(base.glob("*/runtime.txt")):
        if any(k in path.parent.name for k in ("globalrouting","powergrid","repairrouting","extendpower")):
            print("STEP",path.parent.name,path.read_text().strip())
    inputs.check(load(base/"resolved.json"),resolved=True)
    inputs.check(load(base/"config_merged.json"))
    grid, = base.glob("*-mimic-sramcheckpowergrid/state_out.json")
    prior, = base.glob("*-project-extendpowerstripes/state_out.json")
    require(load(grid.with_name("state_in.json"))==load(prior),"Grid preceded stripes")
    values = {k:v for k,v in load(grid)["metrics"].items() if "power_grid_violation" in k}
    print("POST-STRIPE",json.dumps(values))
    require(values["design__power_grid_violation__count"]==0, "Failed post-stripe grid")
    print("REPLAY",json.dumps(report))


if __name__=="__main__":
    root = Path(sys.argv[1])
    if "--fetch" in sys.argv[2:]:
        rows = load(HERE/"stopped-archives.json")
        require(set(archives.validate(rows))=={"reports","partial"} and
                len({(r["head"],r["run"]) for r in rows})==1,"Mixed archives")
        archives.restore(rows,root,[],Path.cwd(),True)
    inspect(root)
