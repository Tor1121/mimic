# SPDX-License-Identifier: Apache-2.0
"""Read DRT iteration summaries, preserving separate invocations and incomplete tails."""
from argparse import ArgumentParser
from collections import Counter
import gzip
import json
from pathlib import Path
import re

# A guides/stubborn pass may skip iteration numbers. Never interpolate them.
START=re.compile(r"^\[INFO DRT-0195\] Start (\d+)(?:st|nd|rd|th) (optimization|guides tiles|stubborn tiles) iteration\.",re.M)
COUNT=re.compile(r"^\[INFO DRT-0199\]\s+Number of violations = (\d+)\.",re.M)
TIME=re.compile(r"^\[INFO DRT-0267\]\s+cpu time = ([0-9:]+), elapsed time = ([0-9:]+),",re.M)
LAYERS=("Metal1","Via1","Metal2","Via2","Metal3","Via3","Metal4")


def seconds(stamp):
    h,m,s=map(int,stamp.split(":"))
    if not 0<=m<60 or not 0<=s<60:
        raise ValueError("Bad DRT duration")
    return h*3600+m*60+s


def summary(text,n):
    by_layer=Counter()
    by_kind={}
    lines=[line.strip() for line in text.strip().splitlines() if line.strip()]
    if n or lines:
        if not lines or not lines[0].startswith("Viol/Layer "):
            raise ValueError("Missing layer table")
        headings=lines[0].split()[1:]
        if not headings or headings!=[x for x in LAYERS if x in headings]:
            raise ValueError("Different layers")
        for line in lines[1:]:
            match=re.fullmatch(r"([A-Za-z][A-Za-z -]*)\s+(\d+(?:\s+\d+)*)",line)
            if not match:
                raise ValueError("Bad table row")
            key=match[1].strip()
            if key in by_kind:
                raise ValueError("Duplicate row")
            counts=dict(zip(headings,map(int,match[2].split()),strict=True))
            by_layer.update(counts)
            by_kind[key]=sum(counts.values())
    if sum(by_layer.values())!=n or sum(by_kind.values())!=n:
        raise ValueError("Layer and category counts must include all markers")
    return dict(count=n,layers=dict(by_layer),categories=by_kind)


def read(data):
    starts=list(START.finditer(data))
    groups=[]
    for j,start in enumerate(starts):
        item=dict(iteration=int(start[1]),mode=start[2])
        if not item["iteration"]:
            groups.append([])
        if not groups or (groups[-1] and item["iteration"]<=groups[-1][-1]["iteration"]):
            raise ValueError("Invalid iteration order")
        stop=starts[j+1].start() if j+1<len(starts) else len(data)
        portion=data[start.end():stop]
        values=list(COUNT.finditer(portion))
        if len(values)>1:
            raise ValueError("Multiple results in one iteration")
        timing=TIME.search(portion,values[0].end()) if values else None
        if timing:
            value=values[0]
            results=summary(portion[value.end():timing.start()],int(value[1]))
            item.update(results,cpu=seconds(timing[1]),elapsed=seconds(timing[2]))
        elif j+1<len(starts):
            raise ValueError("Missing earlier summary")
        groups[-1].append(item)
    return groups


def totals(rows):
    done=[row for row in rows if "count" in row]
    return dict(completed=len(done),cpu=sum(r["cpu"] for r in done),
                elapsed=sum(r["elapsed"] for r in done),
                last=done[-1]["count"] if done else None,
                open_iteration=rows[-1]["iteration"] if len(done)<len(rows) else None)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("log",type=Path)
    p.add_argument("--all",action="store_true")
    a=p.parse_args()
    data=a.log.read_bytes()
    calls=read((gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data).decode())
    if not calls:
        raise SystemExit("No detailed routing iteration started")
    print(json.dumps([dict(**totals(rows),iterations=rows if a.all else rows[-2:])
                      for rows in calls],indent=2))
