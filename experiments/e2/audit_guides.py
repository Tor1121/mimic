# SPDX-License-Identifier: Apache-2.0
"""Read guides from the serialized routing states inside the local dev4 image."""
from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path
import sys

from openroad import Design, Tech


def inspect(path):
    tech = Tech()
    design = Design(tech)
    design.readDb(str(path))
    block = design.getBlock()
    db = block.getDataBase()
    if block.getTech().getDbUnitsPerMicron() != db.getTech().getDbUnitsPerMicron():
        raise ValueError("Different database units")
    for level in (2, 3, 4):
        for t in (block.getTech(), db.getTech()):
            if t.findLayer(f"Metal{level}").getRoutingLevel() != level:
                raise ValueError("Different routing technology")
    sram, = [i for i in block.getInsts() if i.getMaster().isBlock()]
    box = sram.getBBox()
    xs = block.getGCellGrid().getGridX()
    pitch = xs[1] - xs[0]
    counts = Counter()
    uncovered = {}
    interior = Counter()
    for net in block.getNets():
        guides = net.getGuides()
        if len(guides):
            counts[net.getSigType()] += 1
        elif net.getSigType() not in ("POWER", "GROUND"):
            uncovered[net.getName()] = net.getITermCount() + net.getBTermCount()
        for g in guides:
            r = g.getBox()
            if (r.xMin() < box.xMax()-pitch and r.yMin() < box.yMax()-pitch and
                    r.xMax() > box.xMin()+pitch and r.yMax() > box.yMin()+pitch):
                interior[net.getName()] += 1
        counts["boxes"] += len(guides)
    if min(counts[k] for k in ("SIGNAL", "CLOCK", "boxes")) <= 0:
        raise ValueError("Empty routing state")
    with path.open("rb") as f:
        sha = file_digest(f, "sha256").hexdigest()
    return dict(sha256=sha, nets=len(block.getNets()), guided=dict(counts),
                unguided_signal_terminals=uncovered, sram_interior=dict(interior))


if __name__ == "__main__":
    run, dest = map(Path, sys.argv[1:])
    report = {}
    for glob in ("*-openroad-globalrouting", "*-openroad-resizertimingpostgrt",
                 "*-project-repairrouting/guides"):
        folder, = run.glob(glob)
        db = Path(json.loads((folder/"state_out.json").read_bytes())["odb"])
        report[glob[2:]] = inspect(db)
    with dest.open("x") as f:
        json.dump(report, f, sort_keys=True, indent=2)
        print(file=f)
