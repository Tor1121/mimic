"""Keep through traffic clear of the SRAM before detailed routing."""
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
        if g.low < 2 or g.high > 4:
            raise ValueError("unexpected pin or layer")
        if g.X > right:
            if g.low != 3 or g.high != 3 or g.Y != g.y + pitch:
                raise ValueError("wrong direction across right edge")
            across.append(g)
        elif g.Y > top:
            if g.low not in (2, 4) or g.high != g.low or g.X != g.x + pitch:
                raise ValueError("wrong direction across top edge")
            up.append(g)
    if not up or not across:
        raise ValueError("expected crossings of both edges")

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
        via(3, x, g.y)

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
    layers = {i: tech.findLayer("Metal" + str(i)) for i in (2, 3, 4)}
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


if __name__ == "__main__":
    import click
    from reader import click_odb

    @click.command()
    @click_odb
    def main(reader):
        detour(reader.block)

    main()
