# SPDX-License-Identifier: Apache-2.0
"""Recover the electrical part of the proposed split list from the planner's own trace."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile


# The staged verif/layout/electrical.py prints each group before returning
# distinct names, in priority order. Delay repairs get appended afterwards.
PRIORITY = {"fanout":0,"slew":1,"cap":2}
HEADER = re.compile(r"(nom_\S+)  (\d+) slew  (\d+) cap  (\d+) fanout")
ROW = re.compile(r"  (fanout|slew|cap) (\S+)  (\S+)  ([\d.eE+-]+)/([\d.eE+-]+)( ns| pF)?  (\d+) diodes  (.+)")
LEAF = re.compile(r"clknet_leaf_(\d+)_clk_regs")


def require(value, reason):
    if not value:
        raise ValueError(reason)


def trace(flow):
    """Slice bytes, including the original line endings and wire-length units."""
    text=flow.decode().splitlines(keepends=True)
    start,middle,last=[i for i,line in enumerate(text) if HEADER.fullmatch(line.rstrip("\r\n"))]
    end=last+1
    while end<len(text) and ROW.fullmatch(text[end].rstrip("\r\n")):
        end+=1
    return "".join(text[start:end]).encode()


def from_archives(folder,archives):
    logs=[]
    for entry in archives:
        path=folder/(entry["name"]+".zip")
        require(sha256(path.read_bytes()).hexdigest()==entry["sha256"],"Different artifact")
        with ZipFile(path) as z:
            logs.append(z.read("chip/flow.log"))
    require(len(logs)==2 and logs[0]==logs[1],"The two copies of the flow log disagree")
    return trace(logs[0])


def targets(data,metrics):
    reports={}
    totals={}
    order={}
    for line in data.decode().splitlines():
        header=HEADER.fullmatch(line)
        if header:
            corner=header[1]
            require(corner not in reports,"Duplicate corner")
            nets=reports[corner]={}
            counts=Counter()
            expected={kind:metrics[f"design__max_{kind}_violation__count__corner:{corner}"]
                      for kind in PRIORITY}
            require([int(x) for x in header.groups()[1:]]==
                    [expected[k] for k in ("slew","cap","fanout")],"Different metric totals")
            totals[corner]=(expected,counts)
            continue
        match=ROW.fullmatch(line)
        require(reports and match,"Unexpected electrical report row")
        kind,net,length,actual,limit,unit,diodes,where=match.groups()
        require(unit=={"fanout":None,"cap":" pF","slew":" ns"}[kind],"Unexpected units")
        require((kind,net) not in nets,"Duplicate net within a section")
        pins=where.split(", ")
        require(len(set(pins))==len(pins) and all(pins),"Repeated or missing pin")
        counts[kind]+=len(pins)
        nets[kind,net]=dict(pins=pins,actual=float(actual),limit=float(limit),diodes=int(diodes),length=length)
        order[net]=min(order.get(net,3),PRIORITY[kind])
    require(set(reports)=={"nom_fast_1p32V_m40C","nom_slow_1p08V_125C","nom_typ_1p20V_25C"},
            "Need all three corners")
    clocks={}
    for name,nets in reports.items():
        expected,counts=totals[name]
        require(dict(counts)=={k:v for k,v in expected.items() if v},"Wrong pin count for "+name)
        leaves={}
        for (kind,net),record in nets.items():
            leaf=LEAF.fullmatch(net)
            if leaf and kind=="fanout":
                require(record["pins"]==[f"clkbuf_leaf_{leaf[1]}_clk_regs/X"],"Wrong clock driver")
                leaves[net]=record
        clocks[name]=leaves
    return sorted(order,key=lambda n:(order[n],n)),reports,clocks


if __name__=="__main__":
    from argparse import ArgumentParser
    import gzip
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("prefix")
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    data=from_archives(args.folder,json.loads(Path(args.prefix+"-archives.json").read_bytes()))
    metrics=json.loads(gzip.decompress(Path(args.prefix+"-trial-metrics.json.gz").read_bytes()))
    names,reports,clocks=targets(data,metrics)
    print("Distinct proposed nets",len(names),"first",names[:1])
    for corner,nets in clocks.items():
        print(corner,len(nets),"clock branches over the fanout limit")
    with args.output.open("xb") as f:
        f.write(gzip.compress(data,mtime=0))
    print(sha256(data).hexdigest())
