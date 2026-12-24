# SPDX-License-Identifier: Apache-2.0
"""Inspect the actual preferred-direction guides returned by initGuide, without routing."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import all_guides as ag
from diagnose import result_on_copy, verify
from native import inventory

require = ag.check


def groups(rows,xs,ys,dirs):
    """Reader output consists of one-layer spans, including single-tile via landings.

    Connect only along the preferred direction within a span, at a shared
    tile on the same layer, or at the same tile one routing layer away.
    Never bridge empty space or adjacent columns on a vertical layer.
    """
    labels,n = ag.components(rows,xs,ys,dirs)
    roots = list(range(n+1))
    def find(x):
        while x!=roots[x]:
            roots[x] = roots[roots[x]]
            x = roots[x]
        return x
    for (x,y,z),idx in labels.items():
        other = labels.get((x,y,z+1))
        if other is not None:
            roots[find(idx)] = find(other)
    for key,value in labels.items():
        labels[key] = find(value)
    return labels,len(set(labels.values()))


def read_path(net,xs,ys,dirs):
    rows = ag.rows_of(net)
    bad = []
    for lo,hi,(x,y,X,Y),*_ in rows:
        w,h = len(ag.covered(xs,x,X)),len(ag.covered(ys,y,Y))
        if (lo!=hi or lo not in (1,2,3,4) or (lo==1 and (w>1 or h>1)) or
                (w>1 and dirs[lo]!="HORIZONTAL") or (h>1 and dirs[lo]!="VERTICAL")):
            bad.append([lo,hi,x,y,X,Y])
    labels,n = groups(rows,xs,ys,dirs)
    pins = ag.contact_map(net)
    missing = ag.uncovered(pins,rows)
    if not rows or n!=1 or missing or bad:
        example = dict(components=n,missing=missing,bad=bad,pins=pins,rows=rows)
    else:
        example = None
    return [len(rows),len(labels),n,len(pins),len(missing),len(bad),ag.digest(rows)],example


def check_paths(block,required,watched,dest):
    grid = block.getGCellGrid()
    xs = list(grid.getGridX())+[block.getDieArea().xMax()]
    ys = list(grid.getGridY())+[block.getDieArea().yMax()]
    dirs = {t.getRoutingLevel():t.getDirection() for t in block.getDb().getTech().getLayers()
            if t.getRoutingLevel()>0}
    paths = {}
    issues = {}
    totals = Counter()
    for net in block.getNets():
        name = net.getName()
        totals["nets"] += 1
        require(not net.getWire(),"Unexpected routed net")
        if name not in required:
            require(not list(net.getGuides()),"Added guides to a new net")
            continue
        row,problem = read_path(net,xs,ys,dirs)
        paths[name] = row
        if problem:
            issues[name] = problem
        totals["spans"] += row[0]
        totals["guided"] += 1
        totals["connected"] += int(row[2]==1)
        totals["pins"] += row[3]
        totals["missing"] += row[4]
        totals["invalid_spans"] += row[5]
    require(set(paths)==required and totals["nets"]==43886 and totals["pins"]==145363,
            "Missing net or pin in reader output")
    for label,record in (("paths",paths),("failures",issues)):
        (dest/(label+".json.gz")).write_bytes(gzip.compress(
            json.dumps(record,sort_keys=True).encode(),mtime=0))
    report = dict(counts=totals,issues=len(issues),inventory=ag.digest(paths),
                  watched={k:paths[k] for k in sorted(watched)})
    (dest/"projected.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print("PROJECTION",json.dumps({k:v for k,v in report.items() if k!="watched"}),flush=True)
    for k in sorted(watched):
        print("RESOLVED",k,json.dumps(paths[k]),flush=True)
    for n,r in list(sorted(issues.items()))[:10]:
        print("ISSUE",n,r["components"],r["missing"][:3],r["bad"][:2],r["rows"][:4],flush=True)
    # The reader can reach distinct guides through one physical pin.
    # Preserve the complete span-only result. Prove every remaining link.
    from pin_paths import certify
    graph = certify(dest,dest)
    require(graph["unresolved"]==0 and graph["direct"]==totals["connected"] and
            totals["connected"]+graph["through_pin"]==43883,
            "Incomplete preferred-direction guide and pin graph")


def main(db,mode,dest):
    import openroad
    import drt
    prior = verify.load(HERE/"connectivity.json")
    tech = openroad.Tech()
    design = openroad.Design(tech)
    design.readDb(str(db))
    block = tech.getDB().getChip().getBlock()
    raw = ag.file_hash(db)
    if mode=="rc1":
        require(raw==ag.DATABASE,"Wrong source database")
        result_on_copy(block,db,Path("/obstacle.py"),Path("/preserved"),dest)
    else:
        require(mode in ("probe","final"),"Unknown reader mode")
        audit = verify.load(db.parent/"guide-audit.json")
        verify.validate(audit)
        require(audit["overlay"]==prior["protected"]["overlay"] and audit["original"]==ag.ORIGINAL
                and audit["counts"]==prior["protected"]["counts"],"Different planner")
    data = inventory(block)
    require(data["inventory"]==prior["reader"]["inventory"] and data["counts"]==prior["reader"]["counts"],
            "Reader input differs from the verified guide set")
    print("PROJECTION INPUT",mode,raw,json.dumps(data),flush=True)
    if mode=="probe":
        return
    required = {n.getName() for n in block.getNets() if list(n.getGuides())}
    require(len(required)==43883,"Different guided net count")
    design.evalTclString("set_routing_layers -signal Metal2-Metal4 -clock Metal2-Metal4")
    router = design.getTritonRoute()
    params = drt.ParamStruct()
    params.enableViaGen = True
    params.drouteEndIter = 60
    params.orSeed = 42 if mode=="rc1" else -1
    params.verbose = 1
    params.doPa = True
    # The sole difference from the read-only pass. Export the actual
    # internal paths to this disposable in-memory db after traversal.
    params.saveGuideUpdates = True
    params.num_threads = 5
    router.setParams(params)
    router.pinAccess()
    require(router.initGuide(),"Missing guides")
    watched = set(prior["screen"]["before_split"])|set(prior["blocked"])
    check_paths(block,required,watched,dest)
    require(ag.file_hash(db)==raw,"Input bytes changed")
    print("CONNECTED",mode,flush=True)


if __name__=="__main__":
    main(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
