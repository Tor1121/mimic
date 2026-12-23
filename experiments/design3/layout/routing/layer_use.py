# SPDX-License-Identifier: Apache-2.0
"""Count grid intervals spanned by the first global guides. No layout writes."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path


def span(bounds, xs, ys):
    """Guide boxes cover complete cells, including both endpoints."""
    left, bottom, right, top = bounds
    x = xs[right] - xs[left] - 1
    y = ys[top] - ys[bottom] - 1
    if min(x, y) < 0 or (x and y):
        raise ValueError("Expected a row, column or cell")
    return x, y


def inspect(path):
    import odb
    with path.open("rb") as f:
        sha = hashlib.file_digest(f,"sha256").hexdigest()
    db = odb.dbDatabase.create()
    odb.read_db(db, str(path))
    block = db.getChip().getBlock()
    grid = block.getGCellGrid()
    die = block.getDieArea()
    xs = {x:i for i,x in enumerate(grid.getGridX())}
    ys = {y:i for i,y in enumerate(grid.getGridY())}
    xs[die.xMax()] = len(xs)
    ys[die.yMax()] = len(ys)
    if len(xs) != 240 or len(ys) != 99:
        raise ValueError("Different grid")
    limits = dict(SIGNAL=[block.getMinRoutingLayer(), block.getMaxRoutingLayer()],
                  CLOCK=[block.getMinLayerForClock(), block.getMaxLayerForClock()])
    rows = {k:Counter() for k in limits}
    clocks = {}
    for net in block.getNets():
        kind = net.getSigType()
        guides = net.getGuides()
        if not len(guides):
            continue
        row = rows[kind]
        row["nets"] += 1
        used = set()
        first = 0
        for guide in guides:
            layer = guide.getLayer().getName()
            via = guide.getViaLayer().getName()
            if layer not in ("Metal1","Metal2","Metal3","Metal4"):
                raise ValueError("Unexpected guide layer")
            box = guide.getBox()
            dx,dy = span((box.xMin(),box.yMin(),box.xMax(),box.yMax()),xs,ys)
            row[layer+"_boxes"] += 1
            if dx or dy:
                if via != layer:
                    raise ValueError("Multi-cell via")
                row[layer+"_x"] += dx
                row[layer+"_y"] += dy
                used.add(layer)
                if layer == "Metal1":
                    first += dx+dy
            elif via != layer:
                row[layer+"_via"] += 1
            else:
                row[layer+"_single"] += 1
        for layer in used:
            row[layer+"_nets"] += 1
        if kind == "CLOCK":
            sinks = Counter()
            for term in net.getITerms():
                pin = term.getMTerm()
                if pin.getIoType() == "INPUT":
                    sinks[pin.getMaster().getName()+"/"+pin.getName()] += 1
            clocks[net.getName()] = dict(first=first, inputs=sinks)
    return dict(odb=sha, layers=limits, guides=rows, clocks=clocks)


if __name__ == "__main__":
    path = Path(os.environ["ROUTE_ODB"])
    with Path(os.environ["ROUTE_COUNTS"]).open("x") as out:
        print(json.dumps(inspect(path), indent=2, sort_keys=True), file=out)
