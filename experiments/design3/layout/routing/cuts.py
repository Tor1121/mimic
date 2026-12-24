# SPDX-License-Identifier: Apache-2.0
"""Read-only horizontal demand at vertical cuts in a placed OpenROAD database."""
from bisect import bisect_left, bisect_right
from collections import Counter
from hashlib import file_digest
from itertools import accumulate
import json
import os
from pathlib import Path


def demand(cuts, nets):
    """Count a net once only when two complete pin boxes straddle a cut."""
    if not cuts or any(a>=b for a,b in zip(cuts,cuts[1:])):
        raise ValueError("Require increasing cut positions")
    change = [0]*(len(cuts)+1)
    for pins in nets:
        if len(pins)<2 or any(a>=b for a,b in pins):
            raise ValueError("Missing or empty terminal")
        # A terminal touching a cut can connect on the cut itself. Count neither
        # that touch nor projections where the two limiting boxes overlap.
        first = bisect_right(cuts,min(b for a,b in pins))
        stop = bisect_left(cuts,max(a for a,b in pins))
        if first < stop:
            change[first] += 1
            change[stop] -= 1
    return list(accumulate(change[:-1]))


def budget(row_tracks, percent):
    """Ideal budget before obstructions, with the integer rounding of the router."""
    if not row_tracks or min(row_tracks)<=0 or not 0<=percent<100:
        raise ValueError("Unsupported capacity or adjustment")
    return sum(max(1,t*(100-percent)//100) for t in row_tracks)


def assess(cuts, counts, row_tracks):
    if len(cuts)!=len(counts) or not counts:
        raise ValueError("Different lengths")
    worst = max(counts)
    rows = []
    for percent in (30,20,15,10,5,0):
        ideal = budget(row_tracks,percent)
        excess = [max(0,n-ideal) for n in counts]
        rows.append(dict(adjustment_pct=percent,tracks=ideal,cuts_over=sum(n>0 for n in excess),
                         largest_excess=max(excess),sum_excess=sum(excess)))
    return dict(peak=worst,at=[x for x,n in zip(cuts,counts) if n==worst],ideal=rows)


def inspect(source,frame=None):
    import odb
    with source.open("rb") as f:
        sha = file_digest(f,"sha256").hexdigest()
    db = odb.dbDatabase.create()
    odb.read_db(db,str(source))
    block = db.getChip().getBlock()
    layer = db.getTech().findRoutingLayer(3)
    if layer.getName()!="Metal3" or layer.getDirection()!="HORIZONTAL":
        raise ValueError("Wrong horizontal layer")
    grid = block.getGCellGrid()
    if frame is None:
        cuts = list(grid.getGridX())[1:]
        ys = list(grid.getGridY())
        row_tracks = [int(grid.getCapacity(layer,0,j)) for j in range(len(ys))]
        if any(row_tracks[j]!=grid.getCapacity(layer,i,j)
               for i in range(len(cuts)) for j in range(len(ys))):
            raise ValueError("Nonuniform unadjusted capacity")
    else:
        # Earlier placement files have no global grid yet. Project the pin
        # locations at exactly the same physical coordinates used at GRT.
        die=block.getDieArea()
        if grid or block.getDbUnitsPerMicron()!=frame["dbu"] or (
                die.xMin(),die.yMin(),die.xMax(),die.yMax())!=(0,0,1724160,710640):
            raise ValueError("Different grid or die")
        if any(i.getPlacementStatus() not in ("PLACED","FIRM") for i in block.getInsts()):
            raise ValueError("Unplaced instance")
        cuts,row_tracks=frame["x"],frame["tracks_per_row"]
    if sum(row_tracks)!=len(block.findTrackGrid(layer).getGridY()):
        raise ValueError("Capacity differs from track pattern")
    groups = {"SIGNAL":[], "CLOCK":[]}
    ignored = []
    ports = cells = 0
    for net in block.getNets():
        typ = net.getSigType()
        if typ in {"POWER","GROUND"}:
            continue
        terminals = [*net.getITerms(),*net.getBTerms()]
        if len(terminals)<2:
            ignored.append(net.getName())
            continue
        pins = []
        for terminal in terminals:
            box = terminal.getBBox()
            if isinstance(terminal,odb.dbITerm):
                shapes = [r for _,r in terminal.getGeometries()]
                cells += 1
            else:
                shapes = [r for p in terminal.getBPins() for r in p.getBoxes()]
                ports += 1
            if not shapes or min(s.xMin() for s in shapes)<box.xMin() or max(s.xMax() for s in shapes)>box.xMax():
                raise ValueError("Terminal projection misses a shape on "+net.getName())
            pins.append((box.xMin(),box.xMax()))
        groups[typ].append(pins)
    if ignored!=["ena"]:
        raise ValueError("Unexpected unconnected net")
    crossings = {k:demand(cuts,nets) for k,nets in groups.items()}
    total = list(map(sum,zip(*crossings.values())))
    dbu=block.getDbUnitsPerMicron()
    odb.dbDatabase.destroy(db)
    return dict(scope="Minimum distinct nets across each vertical cut. Ideal Metal3 budget only.",
                odb_sha256=sha,dbu=dbu,x=cuts,
                cell_pins=cells,top_pins=ports,
                nets={k:len(nets) for k,nets in groups.items()},ignored=ignored,
                crossings=crossings,tracks_per_row=row_tracks,**assess(cuts,total,row_tracks))


if __name__=="__main__":
    result = inspect(Path(os.environ["ROUTE_ODB"]))
    with Path(os.environ["ROUTE_CUTS"]).open("x") as f:
        print(json.dumps(result,separators=(",",":")),file=f)
    print(result["nets"], result["peak"], result["at"], Counter(result["tracks_per_row"]))
    for row in result["ideal"]:
        print(*row.values())
