# SPDX-License-Identifier: Apache-2.0
"""Keep through traffic clear of the SRAM before detailed routing."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from typing import NamedTuple


class Guide(NamedTuple):
    low: int
    high: int
    x: int
    y: int
    X: int
    Y: int


def bridge(original, right, top, pitch, index):
    """Clip guides at two grid lines and reconnect every crossing on the outside.

    The upper ends use Metal2 or Metal4, the right ends Metal3. Distribute
    the new bends over several rows and columns to avoid putting every
    long signal in one narrow strip. Coordinates are in database units.
    """
    up, across = [], []
    for g in original:
        if g.low < 1 or g.high > 4:
            raise ValueError("unexpected pin or layer")
        if g.X > right:
            if g.low not in (1, 3) or g.high != g.low or g.Y != g.y + pitch:
                raise ValueError("wrong direction across right edge")
            across.append(g)
        elif g.Y > top:
            if g.low not in (2, 4) or g.high != g.low or g.X != g.x + pitch:
                raise ValueError("wrong direction across top edge")
            up.append(g)
    # A path can also come back out through the edge it went in by. One
    # crossing alone leads nowhere, and is refused.
    if len(up) + len(across) < 2:
        raise ValueError("expected crossings of both edges, or two of one")

    x = right + (index % 10) * pitch
    y = top + ((index * 7) % 16) * pitch
    paths = set()

    def via(layer, u, v):
        paths.add(Guide(layer, layer + 1, u, v, u + pitch, v + pitch))

    # Preserve the entire guide outside the blocked area, including
    # every branch. Extend it if necessary to reach the new bend.
    for g in up:
        paths.add(g._replace(y=top, Y=max(y + pitch, g.Y)))
        via(min(3, g.low), g.x, y)
    for g in across:
        paths.add(g._replace(x=right, X=max(x + pitch, g.X)))
        for layer in range(g.low, 4):
            via(layer, x, g.y)

    if not across:
        paths.add(Guide(3, 3, min(g.x for g in up), y, max(g.X for g in up), y + pitch))
    elif not up:
        paths.add(Guide(4, 4, x, min(g.y for g in across), x + pitch, max(g.Y for g in across)))
    else:
        paths.add(Guide(3, 3, min(g.x for g in up), y, x + pitch, y + pitch))
        paths.add(Guide(4, 4, x, min(g.y for g in across), x + pitch, y + pitch))
        via(3, x, y)
    return sorted(paths)


def sideways(guides, candidates, pitch):
    """Give adjacent pin columns a horizontal track and a via at either end.

    Metal2 has vertical tracks. A guide just two grid cells wide on it
    can leave a pin disconnected even though the boxes touch. Reuse any
    existing vias on the trunk. Preserve the pin access guides verbatim.
    """
    pins = {(g.x, g.y) for g in guides if (g.low, g.high) == (1, 2)}
    old, new = set(), set()
    for g in candidates:
        ends = (g.x, g.x + pitch)
        if all(any((x, g.y + shift) in pins for shift in (-pitch, 0, pitch))
               for x in ends):
            old.add(g)
            new.add(g._replace(low=3, high=3))
            for x in ends:
                new.add(Guide(2, 3, x, g.y, x + pitch, g.Y))
    return old, new - guides


def nearby(net, pitch, layers):
    import odb
    boxes = {}
    candidates = set()
    for g in net.getGuides():
        b = g.getBox()
        rect = Guide(g.getLayer().getRoutingLevel(), g.getViaLayer().getRoutingLevel(),
                     b.xMin(), b.yMin(), b.xMax(), b.yMax())
        boxes.setdefault(rect, []).append(g)
        if rect.low == rect.high == 2 and rect.X - rect.x == 2 * pitch and rect.Y - rect.y == pitch:
            candidates.add(rect)
    changeable = {r for r in candidates if not any(g.isConnectedToTerm() or g.isJumper()
                                                   for g in boxes[r])}
    old, new = sideways(set(boxes), changeable, pitch)
    congested = any(g.isCongested() for r in old for g in boxes[r])
    for r in sorted(old):
        for g in boxes[r]:
            odb.dbGuide_destroy(g)
    for g in sorted(new):
        rect = odb.Rect(g.x, g.y, g.X, g.Y)
        odb.dbGuide_create(net, layers[g.low], layers[g.high], rect, congested)
    return len(old)


def detour(block):
    """Edit only guides. Do not move cells, pins, wires or the supply grid."""
    import odb
    sram, = (i for i in block.getInsts() if i.getMaster().isBlock())
    box = sram.getBBox()
    grid = block.getGCellGrid()
    xs, ys = grid.getGridX(), grid.getGridY()
    right = min(x for x in xs if x >= box.xMax())
    top = min(y for y in ys if y >= box.yMax())
    pitch = xs[1] - xs[0]
    if (xs[0] != 0 or ys[0] != 0 or not 0 <= box.xMin() < pitch
            or not 0 <= box.yMin() < pitch or right + 10 * pitch >= xs[-1]
            or top + 16 * pitch >= ys[-1] or any(c != i * pitch for axis in
            (xs, ys) for i, c in enumerate(axis[:-1]))):
        raise ValueError("expected a regular grid and one lower left SRAM")

    tech = block.getDb().getTech()
    layers = {i: tech.findLayer("Metal" + str(i)) for i in (1, 2, 3, 4)}
    plans, near = {}, []
    for net in block.getNets():
        blocked = []
        deep = short = False
        for g in net.getGuides():
            b = g.getBox()
            if (b.xMax() - b.xMin() == 2 * pitch and b.yMax() - b.yMin() == pitch
                    and g.getLayer().getRoutingLevel() == g.getViaLayer().getRoutingLevel() == 2):
                short = True
            if b.xMin() >= right or b.yMin() >= top:
                continue
            blocked.append(g)
            # Leave the rim alone. The memory itself has pins along it.
            if (b.xMin() < box.xMax() - pitch and b.yMin() < box.yMax() - pitch
                    and b.xMax() > box.xMin() + pitch and b.yMax() > box.yMin() + pitch):
                deep = True
        if short and not net.isSpecial():
            near.append(net)
        if not deep:
            continue
        if net.isSpecial() or any(g.isConnectedToTerm() or g.isJumper() for g in blocked):
            raise ValueError("a special net or a pin would be disturbed")
        plans[net.getName()] = net, blocked

    replaced = added = 0
    for index, (_, (net, blocked)) in enumerate(sorted(plans.items())):
        original = []
        for g in blocked:
            b = g.getBox()
            original.append(Guide(g.getLayer().getRoutingLevel(), g.getViaLayer().getRoutingLevel(),
                                  b.xMin(), b.yMin(), b.xMax(), b.yMax()))
        new = bridge(original, right, top, pitch, index)
        congested = any(g.isCongested() for g in blocked)
        for g in blocked:
            odb.dbGuide_destroy(g)
        for g in new:
            rect = odb.Rect(g.x, g.y, g.X, g.Y)
            odb.dbGuide_create(net, layers[g.low], layers[g.high], rect, congested)
        replaced += len(blocked)
        added += len(new)
    print(f"Rerouted guides on {len(plans)} nets, replacing {replaced} boxes with {added}.")
    turns = sum(nearby(net, pitch, layers) for net in near)
    print(f"Moved {turns} short links to horizontal tracks.")
    return len(plans)


# The step around the planner above. It lists every guide near the memory
# first, refuses a net it does not understand, leaves nets with a pin there
# alone, and writes what it did to guide-audit.json.


def file_hash(path):
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_audit(dest, report):
    # Publish the complete inventory atomically. Never replace prior evidence.
    data = json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
    with NamedTemporaryFile(mode="w", dir=dest.parent) as out:
        out.write(data)
        out.flush()
        os.fchmod(out.fileno(), 0o644)  # the host collecting a container's reports
        os.link(out.name, dest)


def box_coords(box):
    return box.xMin(), box.yMin(), box.xMax(), box.yMax()


def flag(value):
    if type(value) not in (bool, int) or value not in (0, 1):
        raise ValueError("Incomplete guide flags")
    return bool(value)


def guide_data(guide, box):
    return {"box": box, "layers": (guide.getLayer().getRoutingLevel(),
                                   guide.getViaLayer().getRoutingLevel()),
            "terminal": flag(guide.isConnectedToTerm()), "jumper": flag(guide.isJumper()),
            "congested": flag(guide.isCongested())}


def fingerprint(net):
    # Preserve multiplicity, including coincident guides with different flags.
    rows = [json.dumps(guide_data(g, box_coords(g.getBox())), sort_keys=True)
            for g in net.getGuides()]
    return sha256(json.dumps(sorted(rows)).encode()).hexdigest()


def inventory(block):
    sram, = (i for i in block.getInsts() if i.getMaster().isBlock())
    a, b, c, d = box_coords(sram.getBBox())
    grid = block.getGCellGrid()
    if grid is None:
        raise ValueError("No GCell grid. Use the repair input ODB after global routing")
    xs, ys = grid.getGridX(), grid.getGridY()
    if len(xs) < 2 or len(ys) < 2 or xs[-1] < c or ys[-1] < d:
        raise ValueError("Incomplete GCell grid")
    right = min(x for x in xs if x >= c)
    top = min(y for y in ys if y >= d)
    pitch = xs[1] - xs[0]
    if (xs[0] != 0 or ys[0] != 0 or not 0 <= a < pitch or not 0 <= b < pitch
            or right + 10*pitch >= xs[-1] or top + 16*pitch >= ys[-1]
            or any(v != i*pitch for axis in (xs, ys) for i, v in enumerate(axis[:-1]))):
        raise ValueError("Unsupported grid or SRAM location")
    geometry = dict(instance=sram.getName(), sram_box=(a, b, c, d),
                    dbu_per_micron=block.getDb().getTech().getDbUnitsPerMicron(),
                    right=right, top=top, pitch=pitch)
    counts = dict(outside=0, rim=0, detour=0, preserve=0, special=0, reject=0)
    names, records, allowed, frozen = set(), {}, [], {}
    guides = 0
    for net in block.getNets():
        name = net.getName()
        if not name or name in names:
            raise ValueError("Missing or duplicate net name")
        names.add(name)
        special = flag(net.isSpecial())
        kind = net.getSigType()
        if not isinstance(kind, str) or not kind:
            raise ValueError("Missing signal type")
        restricted = special or kind in ("POWER", "GROUND", "SUPPLY")
        rows = []
        for g in net.getGuides():
            guides += 1
            x, y, X, Y = box_coords(g.getBox())
            if x >= right or y >= top:
                continue
            row = guide_data(g, (x, y, X, Y))
            row["deep"] = x < c-pitch and y < d-pitch and X > a+pitch and Y > b+pitch
            rows.append(row)
        deep = any(row["deep"] for row in rows)
        protected = any(row["terminal"] or row["jumper"] for row in rows)
        if not rows:
            decision = "outside"
        elif restricted:
            decision = "reject" if deep else "special"
        elif protected:
            decision = "preserve"
        else:
            decision = "detour" if deep else "rim"
        if not (restricted or protected):
            allowed.append(net)
        counts[decision] += 1
        if rows:
            record = dict(kind=kind, special=special, action=decision, deep=deep,
                          iterms=sorted((t.getInst().getName(), t.getMTerm().getName())
                                        for t in net.getITerms()),
                          bterms=sorted(t.getName() for t in net.getBTerms()),
                          blocked=sorted(rows, key=lambda r: (r["box"], r["layers"],
                              r["terminal"], r["jumper"], r["congested"])))
            records[name] = record
            if protected or restricted:
                frozen[name] = net
                record["all_guides_sha256"] = fingerprint(net)
    if not guides or not names:
        raise ValueError("No global routing guides")
    return dict(geometry=geometry, counts=counts, net_count=len(names), guide_count=guides,
                records=records), allowed, frozen


class FilteredBlock:
    """Keep excluded nets out of both original passes, including nearby()."""
    def __init__(self, block, allowed):
        self.block = block
        self.allowed = tuple(allowed)

    def getNets(self):
        return self.allowed

    def __getattr__(self, name):
        return getattr(self.block, name)


def preflight(original, report):
    records, grid = report["records"], report["geometry"]
    rejected = sorted(k for k, r in records.items() if r["action"] == "reject")
    if rejected:
        raise ValueError(f"Deep special or supply nets: {rejected}")
    # The original loop would otherwise begin destroying guides before
    # discovering a bad crossing on a subsequent net.
    names = sorted(k for k, r in records.items() if r["action"] == "detour")
    for index, name in enumerate(names):
        shapes = [original.Guide(*r["layers"], *r["box"]) for r in records[name]["blocked"]]
        try:
            original.bridge(shapes, grid["right"], grid["top"], grid["pitch"], index)
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}: {shapes}") from exc
    return len(names)


def run(original, source_hash, block, db, dest, inspect_only=False):
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    report, allowed, frozen = inventory(block)
    report.update(original=source_hash, overlay=file_hash(Path(__file__)), input_odb=file_hash(db),
                  inspect_only=inspect_only)
    try:
        count = preflight(original, report)
        if not inspect_only:
            changed = original.detour(FilteredBlock(block, allowed))
            if changed != count:
                raise ValueError("Guide planner disagrees with the inventory")
        for name, net in frozen.items():
            if fingerprint(net) != report["records"][name]["all_guides_sha256"]:
                raise ValueError(f"Protected guide changed on {name}")
        report["status"] = "inspected" if inspect_only else "applied"
    except Exception as exc:
        report.update(status="refused", reason=str(exc))
        write_audit(dest, report)
        raise
    write_audit(dest, report)
    print("SRAM guide audit", report["status"], report["counts"], dest)


def main(original, source_hash):
    if sys.argv[1:2] == ["--inspect-only"]:
        # Use the same reader's Tech and Design API, without click_odb's
        # output writer. No script in the repair tree is imported here.
        db_name, expected, dest = sys.argv[2:]
        db = Path(db_name)
        if file_hash(db) != expected:
            raise ValueError("Input ODB digest mismatch")
        from openroad import Tech, Design
        tech = Tech()
        design = Design(tech)
        design.readDb(str(db))
        run(original, source_hash, tech.getDB().getChip().getBlock(), db, Path(dest), True)
        return

    import click
    from reader import click_odb

    @click.command()
    @click_odb
    def apply(reader, input_db):
        params = click.get_current_context().params
        if not params.get("output_odb") or params.get("output_def"):
            raise ValueError("Expected a single ODB output")
        out = Path(params["output_odb"])
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        run(original, source_hash, reader.block, Path(input_db), out.parent / "guide-audit.json")

    apply()


if __name__ == "__main__":
    # The digest names the planner that the first trials used, for the audit file.
    main(sys.modules[__name__], "9da3023ce52425440c76007128e79e48a0826af9dc2309d220415d3052b40065")
