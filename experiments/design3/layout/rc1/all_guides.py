# SPDX-License-Identifier: Apache-2.0
"""Read all guides and their pin contacts before authorising the second rc1 route."""
from bisect import bisect_right
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

ORIGINAL = "9da3023ce52425440c76007128e79e48a0826af9dc2309d220415d3052b40065"
DATABASE = "ca8773a3fb0799480705f87748bca92741fdbedbd142a02e528c633b1b28ee45"
IMAGE = "sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190"
TARGET = "_16068_"


def check(ok, why):
    if not ok:
        raise ValueError(why)


def file_hash(path):
    with path.open("rb") as source:
        return sha256(source.read()).hexdigest()


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def rect(b):
    return b.xMin(), b.yMin(), b.xMax(), b.yMax()


def intersects(a,b):
    return a[0]<b[2] and a[1]<b[3] and a[2]>b[0] and a[3]>b[1]


def covered(axis,low,high):
    check(axis[0]<=low<high<=axis[-1], "Box outside routing grid")
    return range(bisect_right(axis,low)-1,bisect_right(axis,high-1))


def components(rows,xs,ys,directions):
    """A guide spans [lower,upper) in each dimension. Handle the two wider edge cells."""
    edges = defaultdict(set)
    for lo,hi,box,*_ in rows:
        check(lo in directions and hi in directions and abs(lo-hi)<=1, "Unexpected guide layers")
        x,y,X,Y = box
        h = covered(xs,x,X)
        v = covered(ys,y,Y)
        for i in h:
            for j in v:
                for k in range(min(lo,hi),max(lo,hi)+1):
                    key = i,j,k
                    links = edges[key]
                    if k<max(lo,hi):
                        links.add((i,j,k+1))
                    if i+1<h.stop and directions[k]=="HORIZONTAL":
                        links.add((i+1,j,k))
                    if j+1<v.stop and directions[k]=="VERTICAL":
                        links.add((i,j+1,k))
    for u,links in list(edges.items()):
        for w in list(links):
            edges[w].add(u)
    result = {}
    count = 0
    for u in sorted(edges):
        if u in result:
            continue
        stack = [u]
        count += 1
        while stack:
            w = stack.pop()
            if w not in result:
                result[w] = count
                stack.extend(edges[w])
    return result, count


def rows_of(net):
    return sorted((g.getLayer().getRoutingLevel(),g.getViaLayer().getRoutingLevel(),
                   rect(g.getBox()),bool(g.isConnectedToTerm()),bool(g.isJumper()),
                   bool(g.isCongested())) for g in net.getGuides())


def contact_map(net):
    pins = {}
    for t in net.getITerms():
        name = t.getInst().getName()+"/"+t.getMTerm().getName()
        check(name not in pins, "Duplicate instance pin")
        pins[name] = [(layer.getRoutingLevel(),rect(box)) for layer,box in t.getGeometries()]
    for t in net.getBTerms():
        name = "port:"+t.getName()
        check(name not in pins, "Duplicate port")
        pins[name] = [(box.getTechLayer().getRoutingLevel(),rect(box)) for p in t.getBPins()
                      for box in p.getBoxes() if box.getTechLayer()]
    return pins


def uncovered(pins,rows):
    areas = defaultdict(list)
    for lo,hi,box,*_ in rows:
        for layer in range(min(lo,hi),max(lo,hi)+1):
            areas[layer].append(box)
    return sorted(pin for pin,shapes in pins.items() if not any(
        intersects(shape,guide) for layer,shape in shapes for guide in areas[layer]))


def fixed(rows):
    return [r for r in rows if r[3] or r[4]]


def snapshot(block,xs,ys,directions):
    result = {}
    for net in block.getNets():
        name = net.getName()
        check(name and name not in result, "Ambiguous net")
        rows = rows_of(net)
        _, n = components(rows,xs,ys,directions)
        identity = (net.getSigType(),bool(net.isSpecial()),sorted((t.getInst().getName(),t.getMTerm().getName()) for t in net.getITerms()),
                    sorted(t.getName() for t in net.getBTerms()))
        result[name] = (digest(identity),len(rows),digest(rows),digest(fixed(rows)),n)
    return result


def scan(block,planner):
    grid = block.getGCellGrid()
    x0,y0,x1,y1 = rect(block.getDieArea())
    xs,ys = list(grid.getGridX())+[x1],list(grid.getGridY())+[y1]
    check(xs[0]==x0 and ys[0]==y0 and all(a<b for axis in (xs,ys) for a,b in zip(axis,axis[1:])),
          "Invalid grid extent")
    tech = block.getDb().getTech()
    directions = {t.getRoutingLevel(): t.getDirection() for t in tech.getLayers() if t.getRoutingLevel()>0}
    check([directions[i] for i in (2,3,4)]==["VERTICAL","HORIZONTAL","VERTICAL"],
          "Unexpected signal layer directions")
    print("GRID EXTENT",len(xs),len(ys),xs[-2:],ys[-2:],directions,flush=True)
    before = snapshot(block,xs,ys,directions)
    check(len(before)==43886 and sum(t[1] for t in before.values())==514833,"Wrong saved inventory")
    check(before[TARGET][-1]==2, "The negative control must reproduce the split")
    print("BEFORE",json.dumps(dict(nets=len(before),components=Counter(z[-1] for z in before.values()),
                                   split=sorted(k for k,v in before.items() if v[-1]>1)[:24])),flush=True)
    planner(block)
    counts = Counter()
    changed = []
    problems = {}
    listing = {}
    kinds = Counter()
    for net in block.getNets():
        name = net.getName()
        check(name not in listing,"Duplicate after planning")
        identity,old,original,protected,prior = before[name]
        kind = net.getSigType()
        special = bool(net.isSpecial())
        ports = sorted(t.getName() for t in net.getBTerms())
        iterms = sorted((t.getInst().getName(),t.getMTerm().getName()) for t in net.getITerms())
        check(digest((kind,special,iterms,ports))==identity,"Net pins changed")
        n = len(ports)+len(iterms)
        rows = rows_of(net)
        check(digest(fixed(rows))==protected, "Terminal or jumper changed")
        signature = digest(rows)
        if signature!=original:
            check(not special and kind not in ("GROUND","POWER","SUPPLY"),"Changed special net")
            changed.append(name)
        groups,nc = components(rows,xs,ys,directions)
        counts["nets"] += 1
        counts["guides"] += len(rows)
        counts["pins"] += n
        issue = []
        missing = []
        if rows:
            counts["guided"] += 1
            counts["guided_pins"] += n
            kinds[kind] += 1
            if nc!=1:
                counts["split"] += 1
                issue.append("disconnected guides")
            pins = contact_map(net)
            check(len(pins)==n,"Missing some pin geometries")
            missing = uncovered(pins,rows)
            counts["missing_contacts"] += len(missing)
            if missing:
                issue.append("missing pin contact")
        elif kind in ("POWER","GROUND") and special:
            counts["supply_without_guides"] += 1
        elif n<2:
            counts["unused_without_guides"] += 1
        else:
            issue.append("multiple terminals without guides")
        if issue:
            problems[name] = dict(reason=issue,components=nc,pins=n,missing=missing,
                                  rows=rows,shapes={p:pins[p] for p in missing})
        listing[name]=[kind,n,old,len(rows),prior,nc,len(missing),original,signature]
    check(set(listing)==set(before), "Net disappeared")
    check(listing[TARGET][3:6]==[97,2,1] and TARGET in changed, "Expected the two-via repair")
    report = dict(input_sha256=DATABASE,planner_sha256=ORIGINAL,image=IMAGE,
                  counts=counts,kinds=kinds,inventory=digest(listing),changed=sorted(changed),
                  before_split=sorted(k for k,v in before.items() if v[-1]>1),
                  target=listing[TARGET],failed=len(problems),
                  failures=Counter(reason for info in problems.values() for reason in info["reason"]))
    return report, listing, problems


def main(partial,code,out):
    from openroad import Design,Tech
    info = json.loads((partial/"views.json").read_text())["odb"]
    db = partial/"odb"/Path(info["file"]).name
    check(file_hash(db)==DATABASE==info["sha256"] and file_hash(code)==ORIGINAL,"Wrong input")
    tech = Tech()
    design = Design(tech)
    design.readDb(str(db))
    b = tech.getDB().getChip().getBlock()
    report, listing, problems = scan(b,runpy.run_path(str(code))["detour"])
    check(file_hash(db)==DATABASE,"Changed the archived database")
    for name,record in (("all-nets",listing),("issues",problems)):
        (out/(name+".json.gz")).write_bytes(gzip.compress(json.dumps(record,sort_keys=True).encode(),mtime=0))
    (out/"guide-result.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print("ALL GUIDES",json.dumps(report),flush=True)
    for name in sorted(problems)[:18]:
        record = problems[name]
        print("GUIDE ISSUE",name,json.dumps({k:v for k,v in record.items() if k!="rows"}),
              json.dumps(record["rows"][:8]),flush=True)
    check(not problems,"Unconnected guides or missing contacts. Stop before routing.")


if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
