# SPDX-License-Identifier: Apache-2.0
"""Check every reader span, allowing connections only on continuous metal of the same pin."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import all_guides as ag

XS = list(range(0,1713601,7200))+[1724160]
YS = list(range(0,698401,7200))+[710640]
DIR = {1:"HORIZONTAL",2:"VERTICAL",3:"HORIZONTAL",4:"VERTICAL"}
require = ag.check


def meet(a,b):
    """Positive area or a shared segment. A single corner cannot conduct."""
    dx = min(a[2],b[2])-max(a[0],b[0])
    dy = min(a[3],b[3])-max(a[1],b[1])
    return min(dx,dy)>=0 and max(dx,dy)>0


def islands(shapes):
    # A pin name alone is insufficient. Keep separate metal pieces separate.
    todo = set((z,tuple(rect)) for z,rect in shapes)
    while todo:
        layer,box = min(todo)
        todo.remove((layer,box))
        part = [box]
        for a in part:
            for z,b in sorted(todo):
                if z==layer and meet(a,b):
                    todo.remove((z,b))
                    part.append(b)
        yield layer,part


def through_pins(labels,pins,xs=XS,ys=YS):
    parent = {v:v for v in labels.values()}
    def find(v):
        while v!=parent[v]:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v
    proof = []
    for name,shapes in sorted(pins.items()):
        for z,part in islands(shapes):
            touches = {}
            for (i,j,k),component in sorted(labels.items()):
                if k!=z:
                    continue
                cell = (xs[i],ys[j],xs[i+1],ys[j+1])
                for r,box in enumerate(part):
                    if ag.intersects(cell,box):
                        touches.setdefault(find(component),(i,j,r))
            if len(touches)>1:
                ids = sorted(touches)
                for c in ids[1:]:
                    parent[c] = ids[0]
                proof.append(dict(pin=name,layer=z,rectangles=part,
                                  cells=[touches[c] for c in ids]))
    return len({find(v) for v in parent}),proof


def read(p):
    return json.loads(p.read_bytes())


def compressed(p):
    return json.loads(gzip.decompress(p.read_bytes()))


def certify(folder,out):
    from projection import groups

    ref = read(HERE/"path-reference.json")
    report = read(folder/"projected.json")
    paths = compressed(folder/"paths.json.gz")
    cases = compressed(folder/"failures.json.gz")
    require(ag.digest(paths)==ref["inventory"]==report["inventory"] and
            ref["counts"]==report["counts"] and ref["issues"]==report["issues"]==len(cases)==527,
            "Export differs from the original path inventory")
    require(len(paths)==43883 and sum(v[3] for v in paths.values())==145363 and
            sum(v[0] for v in paths.values())==367939 and
            all(v[0]>0 and v[1]>0 and v[2]>=1 and v[4:6]==[0,0] for v in paths.values()),
            "Lost guides, terminals or signal-layer bounds")
    require(set(cases)=={n for n,v in paths.items() if v[2]!=1} and
            not set(cases).intersection(report["watched"]),"Different unresolved groups")
    witness = {}
    failed = {}
    by_count = Counter()
    for name,item in sorted(cases.items()):
        rows = item["rows"]
        pins = item["pins"]
        before = paths[name]
        labels,n = groups(rows,XS,YS,DIR)
        require(not item["missing"] and not item["bad"] and ag.uncovered(pins,rows)==[] and
                [len(rows),len(labels),n,len(pins),0,0,ag.digest(rows)]==before and
                item["components"]==n, "Cannot reproduce "+name)
        remain,proof = through_pins(labels,pins)
        if remain!=1:
            failed[name] = dict(components=remain,pins=pins,rows=rows)
        else:
            require(sum(len(p["cells"])-1 for p in proof)==n-1,"Incomplete witness")
            witness[name] = proof
            by_count[n] += 1
    summary = dict(nets=43886,guided=len(paths),spans=367939,terminals=145363,
                   direct=len(paths)-len(cases),through_pin=len(witness),unresolved=len(failed),
                   inventory=ref["inventory"],before=by_count,witness=ag.digest(witness),
                   links=sum(map(len,witness.values())),
                   pins_with_multiple_boxes=sum(len(p["rectangles"])>1 for v in witness.values() for p in v))
    print("PIN GRAPH",json.dumps(summary),flush=True)
    for name in sorted(witness)[:3]:
        print("PIN LINK",name,json.dumps(witness[name])[:740],flush=True)
    for name in sorted(failed)[:8]:
        print("PIN SPLIT",name,json.dumps(failed[name])[:960],flush=True)
    out.mkdir(parents=True,exist_ok=True)
    (out/"pins.json").write_text(json.dumps(summary,sort_keys=True,indent=2)+"\n")
    for k,items in (("witness",witness),("unresolved",failed)):
        (out/(k+".json.gz")).write_bytes(gzip.compress(json.dumps(items,sort_keys=True).encode(),mtime=0))
    require(not failed and len(witness)==len(cases),"Unresolved physical pin paths")
    return summary


def replay(out):
    sys.path.insert(0,str(HERE.parent.parent/"checks"))
    import archives
    ref = read(HERE/"path-reference.json")
    src = ref["archive"]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"source"
        archives.restore([src],root,[],Path.cwd(),"--fetch" in sys.argv)
        run = root/src["folder"]/"rc1"
        require(read(run/"guide-audit.json")["input_odb"]==ag.DATABASE and
                (run/"version.txt").read_text().strip()=="lln-26.4.post5","Wrong reader inputs")
        certify(run,out)


if __name__=="__main__":
    replay(Path(sys.argv[1]))
