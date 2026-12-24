# SPDX-License-Identifier: Apache-2.0
"""Explain the standalone stop and test the existing preserve entry point in memory only."""
from collections import Counter
import gzip
import json
from pathlib import Path
from types import SimpleNamespace
import runpy
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/"guides")]
import all_guides as ag
import native
import verify


def obstruction(report):
    # Exactly the net predicate at line 140 of 33cdce2e. Include every offender.
    direct = {}
    for net,rec in report["records"].items():
        flags = [g for g in rec["blocked"] if g["terminal"] or g["jumper"]]
        if rec["deep"] and (rec["special"] or flags):
            direct[net] = dict(special=rec["special"],kind=rec["kind"],
                              pins=[p for p in rec["iterms"] if p[0]==report["geometry"]["instance"]],
                              deep=sum(g["deep"] for g in rec["blocked"]),
                              terminal=sum(g["terminal"] for g in flags),
                              jumper=sum(g["jumper"] for g in flags),
                              deep_protected=sum(g["deep"] for g in flags))
    return direct


def result_on_copy(block,db,code,folder,out):
    manifest = verify.stage.stage(code,folder,check=True)
    original = SimpleNamespace(**runpy.run_path(str(folder/"obstacle.py")))
    audit = out/"guide-audit.json"
    original.run(original,ag.ORIGINAL,block,db,audit)
    report = verify.load(audit)
    verify.validate(report)
    ag.check(report["overlay"]==manifest["overlay"] and report["input_odb"]==ag.DATABASE
             and report["original"]==ag.ORIGINAL and report["net_count"]==43886 and
             report["guide_count"]==514833, "Inventory changed")
    blocked = obstruction(report)
    ag.check(blocked,"Did not reproduce the original guard")
    (out/"blocked.json").write_text(json.dumps(blocked,sort_keys=True,indent=2)+"\n")
    print("GUARD INVENTORY",json.dumps(dict(overlay=manifest["overlay"],counts=report["counts"],
          guard=len(blocked),protected=sum(b["deep_protected"]>0 for b in blocked.values()),
          specials=sum(b["special"] for b in blocked.values()),
          jumpers=sum(b["jumper"]>0 for b in blocked.values()),
          terminals=sum(b["terminal"]>0 for b in blocked.values()),
          memory_pins=sum(bool(b["pins"]) for b in blocked.values()),
          audit=ag.file_hash(audit),refused=ag.file_hash(out/"blocked.json"))),flush=True)
    for name in sorted(blocked):
        print("GUARD NET",name,json.dumps(blocked[name]),flush=True)


def examine(problem,xs,ys,directions):
    # Lower bound outside the router. Join *adjacent* intervals in the
    # preferred direction. Also report the optimistic, any-direction count.
    # Neither changes the pass/fail result from the strict screen.
    counts = []
    rows = problem["rows"]
    for both in (False,True):
        groups,n = ag.components(rows,xs,ys,directions)
        parent = list(range(n+1))
        def find(x):
            while x!=parent[x]:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for (x,y,k),label in groups.items():
            for (i,j,axis) in ((x+1,y,"HORIZONTAL"),(x,y+1,"VERTICAL")):
                if (both or directions[k]==axis) and (i,j,k) in groups:
                    parent[find(label)] = find(groups[i,j,k])
        counts.append(len({find(i) for i in groups.values()}))
    return [problem["components"],*counts,len(problem["missing"])]


def run(saved,code,folder,mode,out):
    src = saved/"partial"
    row = json.loads((src/"views.json").read_text())["odb"]
    db = src/"odb"/Path(row["file"]).name
    ag.check(ag.file_hash(db)==ag.DATABASE==row["sha256"] and ag.file_hash(code)==ag.ORIGINAL,
             "Wrong saved data")
    def apply(block):
        result_on_copy(block,db,code,folder,out)
    if mode=="reader":
        native.main(saved,code,"planned",out,apply)
        return
    ag.check(mode=="scan","Unknown screen")
    from openroad import Tech, Design
    tech = Tech()
    design = Design(tech)
    design.readDb(str(db))
    block = tech.getDB().getChip().getBlock()
    report,listing,problems = ag.scan(block,apply)
    ag.check(ag.file_hash(db)==ag.DATABASE,"Changed input")
    x,y,X,Y = ag.rect(block.getDieArea())
    grid = block.getGCellGrid()
    xs,ys = list(grid.getGridX())+[X],list(grid.getGridY())+[Y]
    dirs = {l.getRoutingLevel():l.getDirection() for l in block.getDb().getTech().getLayers()
            if l.getRoutingLevel()>0}
    for name,record in (("all-nets",listing),("issues",problems)):
        (out/(name+".json.gz")).write_bytes(gzip.compress(json.dumps(record,sort_keys=True).encode(),mtime=0))
    report["exceptions"] = {n:examine(p,xs,ys,dirs) for n,p in sorted(problems.items())}
    report["changed_count"] = len(report["changed"])
    report["changed_exceptions"] = sorted(set(problems)&set(report["changed"]))
    (out/"guide-result.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print("SCAN SUMMARY",json.dumps({k:v for k,v in report.items() if k not in
          ("changed","exceptions","before_split","changed_exceptions")}),flush=True)
    for name in ("changed","exceptions","before_split","changed_exceptions"):
        s = json.dumps(report[name],sort_keys=True)
        for i in range(0,len(s),2540):
            print("SCAN RECORD",name,i,s[i:i+2540],flush=True)
    for name in sorted(problems)[:5]:
        print("CONTACT",name,json.dumps(problems[name]["shapes"])[:410],flush=True)
    ag.check(not problems,"Unconnected guides or missing contacts. Stop before routing.")


if __name__=="__main__":
    run(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4],Path(sys.argv[5]))
