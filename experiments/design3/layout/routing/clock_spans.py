# SPDX-License-Identifier: Apache-2.0
"""Compare clock guides from a matched placement on the first and last global passes."""
from argparse import ArgumentParser
from collections import Counter
import gzip
import hashlib
import io
import json
from pathlib import Path

HERE = Path(__file__).parent
X = {x:i for i,x in enumerate([i*7200 for i in range(239)] + [1724160])}
Y = {y:i for i,y in enumerate([i*7200 for i in range(98)] + [710640])}
LAYERS = ("Metal1","Metal2","Metal3","Metal4")
PROFILES = ("original","ndr-none")
LIMITED = ("iters5","iters10")
GROUPED = {"groups-floor":("groups-floor-1","groups-floor-screen1"),
           "groups8-m1":("mixed-1","mixed-screen1")}


def check(test, message):
    if not test:
        raise ValueError(message)


def extract(raw, clocks):
    """Keep the original boxes, including vias. Match on the full escaped net name."""
    stream = io.BytesIO(raw)
    names = set()
    saved = {}
    for line in stream:
        name = line.decode().rstrip("\n")
        check(name and name not in names and stream.readline()==b"(\n","Bad guide header")
        names.add(name)
        lines = []
        for row in stream:
            if row==b")\n":
                break
            lines.append(row)
        else:
            raise ValueError("Truncated guide")
        check(lines, "Empty guide")
        if name in clocks:
            saved[name] = b"".join(lines).decode()
    check(saved.keys()==clocks.keys(), "Missing clock net")
    return saved, len(names)


def count(guides, database):
    """Report spans in cells, counting an N-cell box as N−1 intervals."""
    clocks = database["clocks"]
    check(guides.keys()==clocks.keys(), "Different clocks")
    totals = Counter()
    result = {}
    for name,body in guides.items():
        check(body and body.endswith("\n"),"Missing guide record")
        spans = Counter()
        for line in body.splitlines():
            left,bottom,right,top,layer = line.split()
            check(layer in LAYERS,"Unexpected layer")
            dx = X[int(right)] - X[int(left)] - 1
            dy = Y[int(top)] - Y[int(bottom)] - 1
            check(min(dx,dy)==0,"Invalid guide")
            totals[layer+"_boxes"] += 1
            totals[layer+"_x"] += dx
            totals[layer+"_y"] += dy
            spans[layer] += dx + dy
        check(clocks[name]["first"]==spans["Metal1"],"Different Metal1 spans")
        result[name] = tuple(spans[layer] for layer in LAYERS)
        for layer in LAYERS:
            totals[layer+"_nets"] += int(spans[layer]>0)
    ref = database["guides"]["CLOCK"]
    check(len(result)==ref["nets"] and all(ref.get(k,0)==v for k,v in totals.items()),
          "Different database totals")
    return result


def report(name, controls=HERE, source=None):
    stem = controls / ("e1-49-"+name)
    if name in GROUPED:
        path = Path(str(stem)+"-route.json") if name=="groups8-m1" else stem.with_suffix(".json")
        entry = json.loads(path.read_bytes())
        receipt = dict(entry["global_route"],output_sha256=entry["output_sha256"])
        folder = GROUPED[name][0]
    else:
        receipt = json.loads(stem.with_suffix(".json").read_bytes())["trials"][name]
        folder = name
    database = json.loads(gzip.decompress(Path(str(stem)+"-layers.json.gz").read_bytes()))
    check(database["odb"]==receipt["output_sha256"]["odb"],"Different route")
    sha = receipt["evidence"]["after_grt.guide"]
    stash = Path(str(stem)+"-clock-guides.json.gz")
    if source is not None:
        guide, = (source/"chip/runs"/folder).glob("*-openroad-globalrouting/after_grt.guide")
        raw = guide.read_bytes()
        check(hashlib.sha256(raw).hexdigest()==sha,"Different guide")
        guides,nets = extract(raw, database["clocks"])
        check(nets==receipt["nets"],"Unexpected number of guides")
        count(guides,database)
        obj = dict(sha256=sha, clocks=guides)
        if not stash.exists():
            with stash.open("xb") as out:
                out.write(gzip.compress(json.dumps(obj,sort_keys=True).encode(),mtime=0))
        check(json.loads(gzip.decompress(stash.read_bytes()))==obj,"Changed clock data")
    doc = json.loads(gzip.decompress(stash.read_bytes()))
    check(sha==doc["sha256"],"Different source")
    return count(doc["clocks"],database), database["clocks"], set(receipt["relaxed"])


def resized(name, controls=HERE, source=None, odb_counts=None):
    """Only compare a repair to its own route. Allow the cell drive strengths to change."""
    stem = controls / ("e1-49-"+name)
    saved = Path(str(stem)+"-resized-clocks.json.gz")
    repair = json.loads(Path(str(stem)+"-repair.json").read_bytes())
    last = repair["completed"][-1]
    check(repair["started"]==len(repair["completed"])==2, "Incomplete repair")
    if source is not None:
        folder = GROUPED[name][1] if name in GROUPED else name+("-screen1" if name in LIMITED else "-post")
        guide, = (source/"chip/runs"/folder).glob(
            "*-openroad-resizertimingpostgrt/after_grt.guide")
        raw = guide.read_bytes()
        db = json.loads(odb_counts.read_bytes())
        check(db["odb"]==repair["output_sha256"]["odb"],"Different repaired route")
        guides,nets = extract(raw,db["clocks"])
        check(nets==last["nets"],"Different net count")
        count(guides,db)
        obj = dict(sha256=hashlib.sha256(raw).hexdigest(),clocks=guides,database=db)
        if not saved.exists():
            with saved.open("xb") as out:
                out.write(gzip.compress(json.dumps(obj,sort_keys=True).encode(),mtime=0))
        check(json.loads(gzip.decompress(saved.read_bytes()))==obj,"Changed repair data")
    doc = json.loads(gzip.decompress(saved.read_bytes()))
    db = doc["database"]
    check(db["odb"]==repair["output_sha256"]["odb"],"Wrong repair")
    check(sum(v["nets"] for v in db["guides"].values())==last["nets"],"Wrong net total")
    after = count(doc["clocks"],db)
    before,clocks,_ = report(name,controls,source if name not in PROFILES else None)
    check(before.keys()==after.keys(),"Changed repaired clock names")
    initial = json.loads(gzip.decompress(Path(str(stem)+"-clock-guides.json.gz").read_bytes()))
    def boxes(guides,n):
        return sorted(guides["clocks"][n].splitlines())
    return dict(nets=len(after),before=sum(map(sum,before.values())),after=sum(map(sum,after.values())),
                spans_equal=sum(sum(before[n])==sum(after[n]) for n in clocks),
                layers_equal=sum(before[n]==after[n] for n in clocks),
                boxes_equal=sum(boxes(doc,n)==boxes(initial,n) for n in clocks),
                different_sinks=[n for n in clocks if clocks[n]["inputs"]!=db["clocks"][n]["inputs"]])


def by_layer(name, controls=HERE, source=None):
    """Count spans on a common clock tree for each iteration limit."""
    base,trial = [json.loads((controls/f"e1-49-{p}.json").read_bytes()) for p in ("original",name)]
    check(all(base[k]==trial[k] for k in ("src","version","pdk","requested","placed_sha256")),
          "Different placement or flow")
    old = base["trials"]["original"]["input_sha256"]
    new = trial["trials"][name]["input_sha256"]
    check(all(old[k]==new[k] for k in ("nl","sdc")) and (name=="ndr-none" or old==new),
          "Different router input")
    first,clocks,_ = report("original",controls)
    other,sinks,_ = report(name,controls,source)
    check(clocks==sinks and first.keys()==other.keys(),"Different clock sinks")
    return dict(nets=len(other),per_layer=list(map(sum,zip(*other.values()))),
                intervals=sum(map(sum,other.values())),
                same_layers=sum(first[n]==other[n] for n in first),
                shorter=sum(sum(other[n])<sum(first[n]) for n in first),
                longer=sum(sum(other[n])>sum(first[n]) for n in first))


def compare(controls=HERE, source=None):
    first,clocks,relaxed = report("original",controls,source)
    second,other,none = report("ndr-none",controls,source)
    check(clocks==other and not none,"Different clock nets or relaxation")
    sets = json.loads((controls/"e1-49-spacing.json").read_bytes())["spacing"]
    assigned = set(sets["rule_by_net"])
    check(relaxed <= assigned <= clocks.keys(), "Missing rule")
    def summary(group):
        def spans(profile):
            return [sum(profile[n][i] for n in group) for i in range(4)]
        delta = Counter((sum(second[n])>sum(first[n])) - (sum(second[n])<sum(first[n])) for n in group)
        return dict(nets=len(group),default=spans(first),ordinary=spans(second),
                    shorter=delta[-1],equal=delta[0],longer=delta[1])

    sram, = [name for name,row in clocks.items() if any(k.endswith("/A_CLK") for k in row["inputs"])]
    return dict(reduced=summary(relaxed),retained=summary(assigned-relaxed),
                other=summary(clocks.keys()-assigned),total=summary(clocks.keys()),
                memory=dict(net=sram,assigned=sram in assigned,**summary({sram})))


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,help="Local work directory with both routes")
    views = parser.add_mutually_exclusive_group()
    views.add_argument("--resized",choices=(*PROFILES,*GROUPED,"iters10"))
    views.add_argument("--layers",choices=(*PROFILES,*LIMITED))
    parser.add_argument("--counts",type=Path,help="Output from layer_use.py on the resizer database")
    args = parser.parse_args()
    if args.resized:
        if bool(args.source)!=bool(args.counts):
            parser.error("Specify both --source and --counts to read the resizer output")
        print(resized(args.resized,source=args.source,odb_counts=args.counts))
    elif args.layers:
        print(by_layer(args.layers,source=args.source))
    else:
        for label,values in compare(source=args.source).items():
            print(label, values)
