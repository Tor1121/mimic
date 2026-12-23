# SPDX-License-Identifier: Apache-2.0
"""Size each strip to its original group using legal sites in the placed SRAM floorplan."""
from argparse import ArgumentParser
from bisect import bisect_left
import gzip
from hashlib import sha256
from itertools import accumulate
import json
from pathlib import Path
import re

if __package__:
    from . import partition
else:
    import partition


def columns(body):
    """Count legal positions and sum row-centre heights by site column, in DEF units."""
    pattern = r"^ROW \S+ CoreSite (\d+) (\d+) (N|FS) DO (\d+) BY 1 STEP 480 0 ;$"
    rows = sorted((int(y), int(x), orient, int(w))
                  for x, y, orient, w in re.findall(pattern, body, re.M))
    if len(rows) != 186 or body.count("\nROW ") != len(rows):
        raise ValueError("Missing or extra row")
    count = [0]*3580
    height = [0]*3580
    for i, (y, x, orient, width) in enumerate(rows):
        if (y != 3780*(i+1) or orient != ("FS" if i%2 else "N") or
                (x, width) != ((250560, 3064) if i < 92 else (2880, 3580))):
            raise ValueError("Different placement sites")
        start = (x-2880)//480
        count[start] += 1
        height[start] += y + 1890
    return list(accumulate(count)), list(accumulate(height))


def allocate(weights, counts, heights):
    """Round each cumulative area to its nearest available boundary, in order."""
    if (len(counts) != len(heights) or not weights or not counts or
            min(weights) <= 0 or min(counts) <= 0):
        raise ValueError("Invalid strip inputs")
    total = sum(weights)
    capacity = list(accumulate(counts, initial=0))
    scaled = [n*total for n in capacity]
    out = []
    start = 0
    for weight, running in zip(weights, accumulate(weights), strict=True):
        target = running*capacity[-1]
        j = bisect_left(scaled, target)
        stop = min((j-1, j), key=lambda k: (abs(scaled[k]-target), k))
        area = capacity[stop]-capacity[start]
        if stop <= start or abs(total*area-weight*capacity[-1]) > max(counts)*total:
            raise ValueError("Empty strip or more than one column out")
        moment = sum((2880+480*i+240)*counts[i] for i in range(start, stop))
        out.append(dict(first=start, stop=stop, available=area, used=weight,
                        x=(moment+area//2)//area,
                        y=(sum(heights[start:stop])+area//2)//area))
        start = stop
    if start != len(counts):
        raise ValueError("Unassigned columns")
    return out


def reconstruct(root, before, cell_lef):
    ref = json.loads((root/"e1-49-bands.json").read_bytes())
    cells, edges = partition.graph(before, cell_lef)
    raw = gzip.decompress((root/"e1-49-bands.part.gz").read_bytes())
    if (sha256(raw).hexdigest() != ref["answer"] or
            sha256(partition.hypergraph(cells, edges).encode()).hexdigest() != ref["input"]):
        raise ValueError("Wrong graph or partition")
    labels = [int(n) for n in raw.splitlines()]
    if len(labels) != len(cells) or set(labels) != set(range(8)):
        raise ValueError("Incomplete group assignment")
    order, cuts = partition.boundaries(edges, labels)
    sites = [0]*8
    for w, group in zip(cells.values(), labels, strict=True):
        sites[group] += w
    old = ref["balance"]
    if (order, cuts, sites) != (old["order"], old["cuts"], old["before"]):
        raise ValueError("Did not recover the original groups")
    counts, heights = columns(partition.checked(before, partition.BEFORE))
    bands = allocate([sites[k] for k in order], counts, heights)
    by_id = dict(zip(order, bands, strict=True))
    if (sum(counts) != 618408 or sum(sites) != 266137 or any(
            b["x"] < 250560 and b["y"] < 351540 for b in bands)):
        raise ValueError("Invalid starting position")
    text = "".join(f"{cell} {by_id[i]['x']} {by_id[i]['y']}\n"
                   for cell, i in zip(cells, labels, strict=True))
    return dict(groups=8, cells=len(labels), order=order, sites=sites, cuts=cuts,
                strips=bands, input_def=partition.BEFORE, input_lef=partition.CELLS,
                input=ref["input"], answer=ref["answer"], seed=sha256(text.encode()).hexdigest()), text


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("original", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    entry = json.loads((args.original/"state_in.json").read_bytes())
    lef, = json.loads((args.original/"config.json").read_bytes())["CELL_LEFS"]
    receipt, text = reconstruct(Path(__file__).resolve().parent, Path(entry["def"]), Path(lef))
    args.out.mkdir()
    (args.out/"seed.txt").write_text(text)
    (args.out/"seed.json").write_text(json.dumps(receipt, indent=2)+"\n")
    for band in receipt["strips"]:
        print(band)
