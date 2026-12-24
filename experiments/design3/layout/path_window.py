# SPDX-License-Identifier: Apache-2.0
"""Locate the actual setup and hold shortfalls in six finite post-route reports.

Only the paths printed in those reports are visible. Never infer that a missing
fast path is safe. No heuristic here moves gates or changes the design.
"""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

import clock_compare as clock
import hold_paths
from reopen import archives
from restore import load, require

SLOW = "nom_slow_1p08V_125C"
FAST = "nom_fast_1p32V_m40C"
START = b"Startpoint: "
PIN = re.compile(r"^(\S+)/([A-Za-z0-9_]+)$")
ARC = re.compile(r"^\s*(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+[\^v] "
                 r"(\S+) \(sg13cmos5l_(\w+)\)$",re.M)


def path_record(block):
    data,sep,_ = block.decode().partition("data arrival time")
    require(block.startswith(START) and sep, "Missing data arrival")
    start, = re.findall(r"^Startpoint: (\S+)",data,re.M)
    end, = re.findall(r"^Endpoint: (\S+)",data,re.M)
    ep = data.rstrip().splitlines()[-2].split()[-2]
    slack, = re.findall(rb"\n\s*([-+]?\d+\.\d+)\s+slack \((?:MET|VIOLATED)\)",block)
    require(ep.startswith(end+"/") and end.startswith("_") and start.startswith("_"),
            "Expected a register to register path")
    launch = re.search(re.escape(start)+r"/Q\w* \(sg13cmos5l_\w+\)\n\s+(\S+) \(net\)",data)
    require(launch is not None,"Missing launch net")
    cells,delay = set(),{}
    for fanout,cap,slew,ns,time,pin,kind in ARC.findall(data):
        m = PIN.fullmatch(pin)
        if not m:
            continue
        name = m[1]
        if not cells and name!=start:
            continue
        require(name not in cells, "Duplicate path cell")
        cells.add(name)
        if kind.startswith("dlygate"):
            require(m[2]=="X", "Unexpected delay output")
            delay[name]=round(float(ns),6)
    require(start in cells and 2*len(delay)==data.count("dlygate"),
            "Incomplete register path or delay count")
    return dict(start=start, launch=launch[1], end=ep, slack_ns=float(slack), delay_ns=delay,
                total_delay_ns=round(sum(delay.values()),6),sha256=sha256(block).hexdigest())


def blocks(raw):
    starts = [m.start() for m in re.finditer(START,raw)]
    ends = starts[1:]+[len(raw)]
    require(len(starts)==2000,"Unexpected path count")
    for i,j in zip(starts,ends):
        block = raw[i:j]
        name = block.split(b"\n",2)[1].split()[1].decode()
        yield name,block


def select(blocks_by_kind):
    setup = [v for v in blocks_by_kind["max"].values() if v["slack_ns"]<.50]
    hold = list(blocks_by_kind["min"].values())
    impact = {}
    for gate in sorted({p for row in setup for p in row["delay_ns"]}):
        early = [v for v in hold if gate in v["delay_ns"]]
        late = [v for v in setup if gate in v["delay_ns"]]
        impact[gate] = dict(slow_paths=len(late),printed_fast_paths=len(early),
                            worst_slow_ns=min(v["slack_ns"] for v in late),
                            worst_fast_ns=min((v["slack_ns"] for v in early),default=None))
    return dict(launches=dict(Counter(v["launch"] for v in setup)),delay_use=impact)


def analyze(base,paths,folder):
    measured = clock.read(base)
    mode_data, reports, raw_blocks = {"min":{},"max":{}},{},{}
    late = set()
    for corner in (SLOW,*(c for c in clock.CORNERS if c!=SLOW)):
        reports[corner] = {}
        for mode,field in hold_paths.SPECS:
            file, = paths.glob("*-openroad-stapostpnr/"+corner+"/"+mode+".rpt")
            raw = file.read_bytes()
            table,detail = hold_paths.scan(raw,corner,mode,measured["corners"][corner][field])
            reports[corner][mode] = dict(sha256=sha256(raw).hexdigest(),groups=detail,
                below={str(t):sum(a<t for a,_ in table.values()) for t in (.15,.30,.50,.65,1.0)})
            if (corner,mode) not in ((SLOW,"max"),(FAST,"min")):
                continue
            group = mode_data[mode]
            relevant = {g.encode() for g in late}
            for name,block in blocks(raw):
                common = relevant.intersection(re.findall(rb"\s(hold\d+)/X ",block))
                if b"Path Group: clk\n" not in block:
                    require(not common,"A relevant delay is on an asynchronous path")
                    continue
                if mode=="max" and table.get(name+"/D",(99,))[0]>=.5:
                    continue
                if mode=="min" and table.get(name+"/D",(99,))[0]>=.30 and name+"/D" not in mode_data["max"] \
                        and not common:
                    continue
                p = path_record(block)
                pin = p["end"]
                require(pin not in group and p["slack_ns"]==table[pin][0], "Inconsistent endpoint")
                group[pin]=p
                if mode=="max":
                    require(all(re.fullmatch(r"hold\d+",g) for g in p["delay_ns"]),"Unexpected delay name")
                    late.update(p["delay_ns"])
                raw_blocks[mode+"/"+name+".rpt"]=block
    require(len(mode_data["max"])==reports[SLOW]["max"]["below"]["0.5"],
            "Need explicit review for non-register setup paths")
    require(sum(p["slack_ns"]<.30 for p in mode_data["min"].values())==reports[FAST]["min"]["below"]["0.3"],
            "Need explicit review for non-register hold paths")
    row = dict(scope="Printed paths only. Missing fast paths have unknown slack.",
               profile=measured["profile"],sta=measured["sta_sha256"],reports=reports,
               paths=mode_data,**select(mode_data))
    with ZipFile(folder,"x") as z:
        for k,raw in sorted(raw_blocks.items()):
            z.writestr(ZipInfo(k),raw,compress_type=ZIP_DEFLATED,compresslevel=8)
    return row


def run(rows,cache,out):
    require(len({r["run"] for r in rows})==1,"Different run IDs")
    prefix="d3-e1-49-"
    with TemporaryDirectory() as name:
        tree=Path(name)/"root"
        archives.restore(rows,tree,[prefix+"reports",prefix+"paths"],cache,False)
        out.mkdir()
        doc=analyze(tree/(prefix+"reports")/"evidence",tree/(prefix+"paths"),out/"paths.zip")
        doc["archives"]=[r for r in rows if r["name"] in (prefix+"reports",prefix+"paths")]
        (out/"paths.json").write_text(json.dumps(doc,indent=2,allow_nan=False)+"\n")
    return doc


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path)
    p.add_argument("late",type=Path)
    p.add_argument("cache",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    result=run(load(a.manifest)+load(a.late),a.cache,a.out)
    print(result["launches"])
    for k,v in sorted(result["delay_use"].items(),key=lambda item:-item[1]["slow_paths"])[:8]:
        print(k,v)
