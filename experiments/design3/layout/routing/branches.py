# SPDX-License-Identifier: Apache-2.0
"""Count buffer branches separately from their original connections. Read only."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
from statistics import median


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def extract(source):
    import odb
    db=odb.dbDatabase.create()
    odb.read_db(db,str(source))
    block=db.getChip().getBlock()
    cells={i.getName():[i.getMaster().getName(),*i.getLocation()] for i in block.getInsts()}
    nets={}
    for net in block.getNets():
        kind=net.getSigType()
        if kind in ("POWER","GROUND"):
            continue
        pins=[]
        for t in net.getITerms():
            m=t.getMTerm()
            r=t.getBBox()
            pins.append([t.getInst().getName(),m.getName(),m.getIoType(),r.xMin(),r.xMax()])
        for t in net.getBTerms():
            r=t.getBBox()
            # An input port drives an internal net.
            driver={"INPUT":"OUTPUT","OUTPUT":"INPUT"}[t.getIoType()]
            pins.append([None,t.getName(),driver,r.xMin(),r.xMax()])
        nets[net.getName()]=[kind,pins]
    odb.dbDatabase.destroy(db)
    return cells,nets


def trees(cells,nets):
    buffers={c for c,(t,x,y) in cells.items()
             if re.fullmatch(r"sg13cmos5l_(?:buf_(?:1|2|4|8|16)|dlygate4sd3_1)",t)}
    inputs,outputs={},{}
    for n,(kind,pins) in nets.items():
        require(kind in ("SIGNAL","CLOCK") and sum(p[2]=="OUTPUT" for p in pins)==1,
                "Expected one driver")
        for c,p,role,a,b in pins:
            require(a<b and role in ("INPUT","OUTPUT") and (c is None or c in cells),"Bad pin")
            if c in buffers:
                table,label=(inputs,"A") if role=="INPUT" else (outputs,"X")
                require(c not in table and p==label,"Bad buffer pin")
                table[c]=n
    require(set(inputs)==buffers,"Unconnected buffer")
    # A dummy clock load has no output signal. It is a real sink.
    for c in buffers-outputs.keys():
        require(re.fullmatch(r"clkload\d+",c) and nets[inputs[c]][0]=="CLOCK",
                "Missing buffer output")
    parent={out:inputs[c] for c,out in outputs.items()}
    groups=defaultdict(list)
    for n in nets:
        root=n
        seen=set()
        while root in parent:
            require(root not in seen,"Buffer loop")
            seen.add(root)
            root=parent[root]
        require(nets[root][0]==nets[n][0],"Signal changes type across buffer")
        groups[root].append(n)
    return groups,outputs


def span(xs,pins):
    # Compare the entire terminal boxes, including pins of large cells.
    return range(bisect_right(xs,min(p[-1] for p in pins)),
                 bisect_left(xs,max(p[-2] for p in pins)))


def crossings(cells,nets,xs):
    require(xs and xs==sorted(set(xs)),"Cuts must be increasing")
    groups,fold=trees(cells,nets)
    result={t:{k:[0]*len(xs) for k in ("endpoints","repeat","local","inside","physical",
                                      "instruction_q","register_q","pc_q")}
            for t in ("SIGNAL","CLOCK")}
    for root,names in groups.items():
        kind,pins=nets[root]
        row=result[kind]
        cell,pin,_,_,_=next(p for p in pins if p[2]=="OUTPUT")
        label=(cell or "").replace("\\","")
        signal=root.replace("\\","")
        tags=[]
        if pin=="Q":
            if re.fullmatch(r"u_core\.g_sm\[\d\]\.g_word\[\d+\]\.u_word\.g_bit\[\d+\]\.genblk1\.g_latch\.u_latch",label):
                tags.append("instruction_q")
            if re.fullmatch(r"u_core\.g_sm\[\d\]\.d_(?:x|y|isr|osr)\[\d+\]",signal):
                tags.append("register_q")
            if re.fullmatch(r"u_core\.g_sm\[\d\]\.pc\[\d\]",signal):
                tags.append("pc_q")
        counts=Counter(i for n in names for i in span(xs,nets[n][1]))
        ends=[p for n in names for p in nets[n][1] if p[0] not in fold]
        require(len(ends)>=2 or root=="ena","Tree without loads")
        original=span(xs,ends)
        for i in original:
            row["endpoints"][i]+=1
            row["inside"][i]+=int(not counts[i])
            row["repeat"][i]+=max(0,counts[i]-1)
        for i,count in counts.items():
            row["physical"][i]+=count
            if i not in original:
                row["local"][i]+=count
            for k in tags:
                row[k][i]+=count
    return result,Counter(nets[n][0] for n in fold.values())


def banks(cells):
    found=defaultdict(dict)
    for c,(t,x,y) in cells.items():
        m=re.fullmatch(r"u_core\.g_sm\[(\d)\]\.g_word\[(\d+)\]\.u_word\.g_bit\[(\d+)\]\.genblk1\.g_latch\.u_latch",
                       c.replace("\\",""))
        if not m:
            continue
        i,word,bit=map(int,m.groups())
        require(t=="sg13cmos5l_dlhrq_1" and (word,bit) not in found[i],"Bad bit cell")
        found[i][word,bit]=x
    require(set(found)==set(range(4)) and
            all(set(f)=={(w,b) for w in range(32) for b in range(16)} for f in found.values()),
            "Missing instruction cells")
    return [[min(xs),median(xs),max(xs)] for xs in (found[i].values() for i in range(4))]


def compare(cells,nets,frame):
    rows,folded=crossings(cells,nets,frame["x"])
    for kind,row in rows.items():
        require(row["physical"]==frame["crossings"][kind],"Different terminal projections")
        for i,count in enumerate(row["physical"]):
            require(count==row["endpoints"][i]+row["repeat"][i]+row["local"][i]-row["inside"][i],
                    "Branches do not add up")
    return dict(odb_sha256=frame["odb_sha256"],bank_x_dbu=banks(cells),
                folded=folded,counts=rows)


if __name__=="__main__":
    source=Path(os.environ["ROUTE_ODB"])
    frame=json.loads(Path(os.environ["ROUTE_CUTS"]).read_bytes())
    with source.open("rb") as f:
        require(file_digest(f,"sha256").hexdigest()==frame["odb_sha256"],"Wrong ODB")
    report=compare(*extract(source),frame)
    with Path(os.environ["BRANCHES"]).open("x") as f:
        print(json.dumps(report,separators=(",",":")),file=f)
    print(report["folded"],report["bank_x_dbu"])
    for x in frame["at"]:
        print(x,{k:{a:r[frame["x"].index(x)] for a,r in v.items()} for k,v in report["counts"].items()})
