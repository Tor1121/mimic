# SPDX-License-Identifier: Apache-2.0
"""A graph of the saved guide cells. It does not model detailed pin access or track DRC."""
from collections import defaultdict
from pathlib import Path
import json
import runpy
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from guides import stage
from restore import digest, load, require


def regions(guides, pitch, preferred=True):
    # Each rectangle covers complete grid cells. Within that rectangle,
    # allow via transitions and motion along the layer's preferred axis.
    graph = defaultdict(set)
    for lo, hi, x0, y0, x1, y1 in guides:
        require(1<=lo<=hi<=4 and hi-lo<=1 and x0<x1 and y0<y1 and
                all(i%pitch==0 for i in (x0,y0,x1,y1)), "Bad guide")
        for x in range(x0,x1,pitch):
            for y in range(y0,y1,pitch):
                for k in range(lo,hi+1):
                    node = x,y,k
                    edges = graph[node]
                    if k<hi:
                        edges.add((x,y,k+1))
                    if x+pitch<x1 and (not preferred or k==3):
                        edges.add((x+pitch,y,k))
                    if y+pitch<y1 and (not preferred or k in (2,4)):
                        edges.add((x,y+pitch,k))
    for a,edges in list(graph.items()):
        for b in list(edges):
            graph[b].add(a)
    groups = {}
    count = 0
    for start in sorted(graph):
        if start in groups:
            continue
        count += 1
        visit = [start]
        while visit:
            point = visit.pop()
            if point in groups:
                continue
            groups[point] = count
            visit.extend(graph[point])
    return groups


def describe(guides, pitch, pins, preferred=True):
    groups = regions(guides,pitch,preferred)
    components = defaultdict(list)
    for pin,addr in sorted(pins.items()):
        components[groups[addr]].append(pin)
    return dict(vertices=len(groups),regions=len(set(groups.values())),
                pins=sorted(components.values()))


def inspect(data, original):
    require(data["classification"] is None and data["kind"]=="SIGNAL" and
            not data["special"] and not data["ports"], "Unexpected net type or location")
    require(digest(original)==stage.ORIGINAL,"Unrecognized guide planner")
    defs = runpy.run_path(str(original))
    make = defs["Guide"]
    pitch = data["geometry"]["pitch"]
    source = data["guides"]
    guides = [make(*g["layers"],*g["box"]) for g in source]
    candidates = {g for g,d in zip(guides,source) if g.low==g.high==2 and
                  g.X-g.x==2*pitch and g.Y-g.y==pitch and not (d["terminal"] or d["jumper"])}
    require(len(set(guides))==len(guides), "Duplicate guide")
    pins = {}
    for pin in data["contacts"]:
        i, = pin["guides"]
        g = guides[i]
        require(source[i]["terminal"] and (g.low,g.high)==(1,2) and
                any(layer==1 and x<g.X and X>g.x and y<g.Y and Y>g.y
                    for layer,(x,y,X,Y) in pin["shapes"]), "Pin missing a contact")
        pins[pin["instance"]+"/"+pin["pin"]] = (g.x,g.y,1)
    require(len(pins)==3, "Missing pin")
    remove, add = defs["sideways"](set(guides), candidates, pitch)
    trial = set(guides).difference(remove).union(add)
    require(all(guides[i] in trial for i,d in enumerate(source) if d["terminal"]),
            "A pin access would change")
    return dict(name=data["net"],pitch=pitch,unrestricted=describe(guides,pitch,pins,False),
                preferred=describe(guides,pitch,pins),remove=sorted(remove),add=sorted(add),
                hypothetical=describe(trial,pitch,pins))


def replay(inspection, partial, original):
    receipt = load(inspection/"net.json")
    require(receipt.pop("input")==load(partial/"views.json")["odb"],"Different input ODB")
    require(receipt==load(HERE/"stopped-net.json"), "Changed contact or guide geometry")
    result = inspect(receipt,original)
    print("BACKBONE",json.dumps(result),flush=True)
    require(result["unrestricted"]["regions"]==result["hypothetical"]["regions"]==1 and
            result["preferred"]["regions"]==2 and len(result["remove"])==1 and
            len(result["add"])==3,"Different topology")
    return result


if __name__=="__main__":
    replay(*map(Path,sys.argv[1:]))
