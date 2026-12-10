#!/usr/bin/env python3
"""Run the tile's power stripes over a memory macro's own supply columns.

A Tiny Tapeout tile has one layer of power grid: vertical stripes, VPWR
and VGND in turn, that run the tile's whole height and are the tile's power
pins. The flow's power-grid step (OpenROAD's pdngen) cuts every stripe that
would cross a macro, because it reads the macro's abstract, and leaves the
piece above the macro. A macro that takes its supply on the same layer, as
IHP's SRAMs do on columns that run their whole height, is then connected to
nothing.

This step puts each cut stripe back, on the macro's terms:

  1. A cut stripe is a stripe shorter than the longest stripe of its net.
     Every cut stripe must be explained by a macro below or above it; one
     that is not stops the step.
  2. A column of a macro is a tall supply pin shape on the stripe layer. A
     stripe may run on a column of its own net if nothing of another net,
     and no signal pin, is nearer to it than the layer's spacing.
  3. Each cut stripe goes to the nearest column of its net that is still
     free. The stripe takes the column's width, and the full height of the
     tile's other stripes, so that it lies on the macro's own metal.
  4. Every connection the cut stripe had to a standard-cell rail (a stack
     of vias, which pdngen made above the macro) moves with it, to the same
     rail at the stripe's new place. The rail must reach that far.
  5. The tile's power pin loses the cut piece and gains the new stripe.
  6. More stripes can be asked for by name: a net and the centre of a
     column ("VPWR 31.505", in microns). Each must be a free column of
     that net; it gets a stripe like the others and a via stack on every
     rail that the moved stripes of its net at that macro are joined to.

It stops, changing nothing, if a supply pin of a macro would be left
without a stripe, if two stripes of different nets would come closer than
the layer's spacing, or if a moved via would miss its rail.

What this step does not look at is the abstract's blockages: on Metal4 the
SRAM's abstract marks a band as occupied where the layout has no metal.
Whether every stripe lies only on real shapes of its own net or over empty
space is checked afterwards, on the finished layout and the macro's layout
file, by verif/layout/macro_supply.py.

The idea of moving a tile stripe onto the macro's nearest supply column
is not ours: another entry to the competition does it in its public flow,
and our first trial builds ran that entry's script (docs/store-study.md,
"The power grid over the macro"). This file is this project's own work,
written from that idea and from OpenROAD's database interface, with none of
the other entry's code.

Everything up to `_scene` is plain Python on plain tuples in database
units and is tested by sw/tests/test_macro_stripes.py. The rest reads and
writes OpenROAD's database and runs inside the flow:

    openroad -python flow/macro_stripes.py --output-def OUT.def \\
        --output-odb OUT.odb IN.odb
"""
import sys
from collections import namedtuple

Stripe = namedtuple("Stripe", "net x1 y1 x2 y2")          # a vertical piece of the grid
Via = namedtuple("Via", "net name x y width")             # one via of a stack, at its centre
Rail = namedtuple("Rail", "net x1 y1 x2 y2")              # a standard-cell row's supply rail
Pin = namedtuple("Pin", "name net x1 y1 x2 y2")           # one shape of a macro pin; net is None for a signal
Macro = namedtuple("Macro", "name x1 y1 x2 y2 pins")      # a placed macro and its pin shapes on the stripe layer
Plan = namedtuple("Plan", "remove add moved_vias notes")  # moved_vias: (via, new x)


class StripeError(Exception):
    pass


def _gap(a1, a2, b1, b2):
    """Distance between two intervals; negative when they overlap."""
    return max(a1, b1) - min(a2, b2)


def columns(macro, spacing):
    """{net: [(x1, x2), ...]}: the columns of `macro` a stripe may run on.

    A column is the x-range of a tall supply pin shape. It is dropped if any
    pin shape of another net, or of a signal, is nearer than `spacing`: a
    stripe runs the whole height, so the other shape's height does not
    matter.
    """
    out = {}
    for p in macro.pins:
        if p.net is None or (p.y2 - p.y1) <= (p.x2 - p.x1):
            continue
        clear = all(q.net == p.net or _gap(p.x1, p.x2, q.x1, q.x2) >= spacing
                    for q in macro.pins)
        if clear and (p.x1, p.x2) not in out.setdefault(p.net, []):
            out[p.net].append((p.x1, p.x2))
    return {net: sorted(c) for net, c in out.items()}


def cut_stripes(stripes):
    """{(net, x1, x2): [pieces]} for every stripe shorter than its net's longest."""
    full = {}
    for s in stripes:
        lo, hi = full.get(s.net, (s.y1, s.y2))
        full[s.net] = (min(lo, s.y1), max(hi, s.y2))
    groups = {}
    for s in stripes:
        groups.setdefault((s.net, s.x1, s.x2), []).append(s)
    cut = {}
    for key, pieces in groups.items():
        lo, hi = full[key[0]]
        covered = sorted((p.y1, p.y2) for p in pieces)
        whole = covered[0][0] <= lo and covered[-1][1] >= hi and all(
            a[1] >= b[0] for a, b in zip(covered, covered[1:]))
        if not whole:
            cut[key] = pieces
    return cut, full


def owner(key, pieces, full, macros, reach):
    """The macro that explains a cut stripe: it lies where the stripe is missing."""
    net, x1, x2 = key
    lo, hi = full[net]
    covered = sorted((p.y1, p.y2) for p in pieces)
    missing, at = [], lo
    for a, b in covered:
        if a > at:
            missing.append((at, a))
        at = max(at, b)
    if at < hi:
        missing.append((at, hi))
    found = [m for m in macros
             if _gap(x1, x2, m.x1, m.x2) <= reach
             and any(_gap(a, b, m.y1, m.y2) < 0 for a, b in missing)]
    if len(found) != 1:
        raise StripeError(
            "%s stripe at x = %d..%d is cut and %d macros explain it"
            % (net, x1, x2, len(found)))
    return found[0]


def plan(stripes, vias, rails, macros, spacing, reach, extra=()):
    """Decide what to remove and what to add. Raises StripeError; changes nothing.
    `extra`: [(net, centre of a column), ...], more stripes asked for by name.
    In the Plan, `moved_vias` is [(via, new x)]: a via to take away (None for
    a via that is only added) and where one like it goes."""
    cut, full = cut_stripes(stripes)
    notes = []
    by_macro = {}
    for key, pieces in sorted(cut.items()):
        by_macro.setdefault(owner(key, pieces, full, macros, reach).name, []).append(key)

    remove, add, moved = [], [], []
    extra = list(extra)
    for m in macros:
        keys = by_macro.get(m.name, [])
        cols = columns(m, spacing)
        placed = []
        for net in sorted({k[0] for k in keys}):
            want = [k for k in keys if k[0] == net]
            free = list(cols.get(net, []))
            # nearest pair first; ties go to the stripe, then the column, further left
            pairs = sorted((abs((k[1] + k[2]) - (c[0] + c[1])), k, c) for k in want for c in free)
            done_k, done_c = set(), set()
            for d2, k, c in pairs:
                if k in done_k or c in done_c:
                    continue
                done_k.add(k)
                done_c.add(c)
                placed.append((k, c))
                notes.append("%s: %s stripe at x = %d moved by %+d onto the column at x = %d"
                             % (m.name, net, (k[1] + k[2]) // 2,
                                ((c[0] + c[1]) - (k[1] + k[2])) // 2, (c[0] + c[1]) // 2))
            left = [k for k in want if k not in done_k]
            if left:
                raise StripeError("%s: no free %s column for the stripe at x = %d..%d"
                                  % (m.name, net, left[0][1], left[0][2]))
        for k, c in placed:
            net = k[0]
            new = Stripe(net, c[0], full[net][0], c[1], full[net][1])
            if (c[0] + c[1]) % 2:
                raise StripeError("%s: the column at x = %d..%d has no centre on the grid" % (m.name, c[0], c[1]))
            nx = (c[0] + c[1]) // 2
            add.append(new)
            for p in cut[k]:
                remove.append(p)
                for v in vias:
                    if v.net == net and p.x1 <= v.x <= p.x2 and p.y1 <= v.y <= p.y2:
                        half = (v.width + 1) // 2
                        if _gap(v.y, v.y, m.y1, m.y2) < 0:
                            raise StripeError("%s: a via of the %s stripe at x = %d lies over the macro"
                                              % (m.name, net, v.x))
                        if not any(r.net == net and r.y1 <= v.y <= r.y2
                                   and r.x1 <= nx - half and nx + half <= r.x2 for r in rails):
                            raise StripeError("%s: no %s rail at y = %d reaches x = %d" % (m.name, net, v.y, nx))
                        moved.append((v, nx))
        # stripes asked for by name, on columns of this macro
        taken = {(k[0], c) for k, c in placed}
        for net, centre in [e for e in extra]:
            col = [c for c in cols.get(net, []) if c[0] + c[1] == 2 * centre]
            if not col:
                continue
            extra.remove((net, centre))
            if (net, col[0]) in taken:
                raise StripeError("%s: the %s column at x = %d has a stripe already" % (m.name, net, centre))
            taken.add((net, col[0]))
            rows = sorted({(v.name, v.y, v.width) for v, nx in moved if v.net == net
                           and any(k[0] == net and (c[0] + c[1]) // 2 == nx for k, c in placed)})
            if not rows:
                raise StripeError("%s: no moved %s stripe to take the rail connections from for x = %d" % (m.name, net, centre))
            add.append(Stripe(net, col[0][0], full[net][0], col[0][1], full[net][1]))
            notes.append("%s: one more %s stripe, as asked, on the column at x = %d" % (m.name, net, centre))
            for name, y, width in rows:
                half = (width + 1) // 2
                if not any(r.net == net and r.y1 <= y <= r.y2 and r.x1 <= centre - half and centre + half <= r.x2 for r in rails):
                    raise StripeError("%s: no %s rail at y = %d reaches x = %d" % (m.name, net, y, centre))
                moved.append((Via(net, name, None, y, width), centre))
        # every supply pin of the macro must have a stripe of its net on one of its shapes
        for name, net in sorted({(p.name, p.net) for p in m.pins if p.net}):
            shapes = [p for p in m.pins if p.name == name]
            if not any(s.net == net and _gap(s.x1, s.x2, p.x1, p.x2) < 0 for s in add for p in shapes):
                raise StripeError("%s: pin %s would have no %s stripe" % (m.name, name, net))

    if extra:
        raise StripeError("no free column for the stripe asked for: %s at x = %d" % extra[0])
    kept = [s for s in stripes if s not in remove]
    for s in add:
        for t in kept + add:
            if t.net != s.net and _gap(s.x1, s.x2, t.x1, t.x2) < spacing and _gap(s.y1, s.y2, t.y1, t.y2) < 0:
                raise StripeError("%s stripe at x = %d..%d would be %d from the %s stripe at x = %d..%d"
                                  % (s.net, s.x1, s.x2, _gap(s.x1, s.x2, t.x1, t.x2), t.net, t.x1, t.x2))
        for m in macros:                                    # a stripe crosses every macro in its way
            for q in m.pins:
                if q.net != s.net and _gap(s.x1, s.x2, q.x1, q.x2) < spacing:
                    raise StripeError("%s stripe at x = %d..%d would be %d from pin %s of %s"
                                      % (s.net, s.x1, s.x2, _gap(s.x1, s.x2, q.x1, q.x2), q.name, m.name))
    if len(set(add)) != len(add):
        raise StripeError("two stripes on one column")
    return Plan(remove, add, moved, notes)


# ---------------------------------------------------------------------------
# OpenROAD's database
# ---------------------------------------------------------------------------

def _to_chip(inst, master, rect):
    """A rectangle of the master, in the block's coordinates, for the four
    orientations that keep a column a column."""
    x1, y1, x2, y2 = rect
    bb = inst.getBBox()
    w, h = master.getWidth(), master.getHeight()
    if not (0 <= x1 <= x2 <= w and 0 <= y1 <= y2 <= h):
        raise StripeError("%s: a pin shape lies outside the macro's outline" % inst.getName())
    orient = str(inst.getOrient())
    if orient in ("MY", "R180"):
        x1, x2 = w - x2, w - x1
    if orient in ("MX", "R180"):
        y1, y2 = h - y2, h - y1
    if orient not in ("R0", "MX", "MY", "R180"):
        raise StripeError("%s is turned by a quarter (%s): its columns would be rows" % (inst.getName(), orient))
    return bb.xMin() + x1, bb.yMin() + y1, bb.xMin() + x2, bb.yMin() + y2


def _static(odb, cls, name):
    """A static method of the database, under either of the two names its
    Python interface has had: odb.dbBox.create or odb.dbBox_create."""
    f = getattr(getattr(odb, cls), name, None)
    return f if f is not None else getattr(odb, "%s_%s" % (cls, name))


def _via_xy(box):
    try:
        p = box.getViaXY()
        try:
            return p.x(), p.y()
        except AttributeError:
            return p[0], p[1]
    except Exception:
        return (box.xMin() + box.xMax()) // 2, (box.yMin() + box.yMax()) // 2


def _scene(block):
    """Read stripes, vias, rails and macros; keep the database objects by key."""
    nets = {n.getName(): n for n in block.getNets()
            if n.isSpecial() and str(n.getSigType()) in ("POWER", "GROUND")}
    stripes, vias, rails, handle = [], [], [], {}
    layers = set()
    for name, net in sorted(nets.items()):
        for swire in net.getSWires():
            for box in swire.getWires():
                if box.isVia():
                    via = box.getBlockVia() or box.getTechVia()
                    x, y = _via_xy(box)
                    v = Via(name, via.getName(), x, y, box.xMax() - box.xMin())
                    vias.append(v)
                    handle.setdefault(("via", v), []).append((swire, box, via))
                    continue
                rect = (box.xMin(), box.yMin(), box.xMax(), box.yMax())
                shape = str(box.getWireShapeType())
                if shape == "FOLLOWPIN":
                    rails.append(Rail(name, *rect))
                elif shape == "STRIPE" and rect[3] - rect[1] > rect[2] - rect[0]:
                    s = Stripe(name, *rect)
                    stripes.append(s)
                    layers.add(box.getTechLayer().getName())
                    handle.setdefault(("stripe", s), []).append((swire, box, box.getTechLayer()))
                    handle["layer"] = box.getTechLayer()
    if len(layers) != 1:
        raise StripeError("the grid's vertical stripes are on %s: one layer expected" % (sorted(layers) or "no layer"))
    layer = layers.pop()

    macros = []
    for inst in block.getInsts():
        master = inst.getMaster()
        if not str(master.getType()).startswith("BLOCK"):
            continue
        pins = []
        for iterm in inst.getITerms():
            mterm = iterm.getMTerm()
            net = iterm.getNet()
            supply = net is not None and net.getName() in nets      # what the database connects it to
            if not supply and str(mterm.getSigType()) in ("POWER", "GROUND"):
                raise StripeError("%s: supply pin %s is connected to no supply net" % (inst.getName(), mterm.getName()))
            for mpin in mterm.getMPins():
                for geo in mpin.getGeometry():
                    lay = geo.getTechLayer()
                    if lay is None or lay.getName() != layer:
                        continue
                    rect = _to_chip(inst, master, (geo.xMin(), geo.yMin(), geo.xMax(), geo.yMax()))
                    pins.append(Pin(mterm.getName(), net.getName() if supply else None, *rect))
        bb = inst.getBBox()
        macros.append(Macro(inst.getName(), bb.xMin(), bb.yMin(), bb.xMax(), bb.yMax(), pins))
    return nets, layer, stripes, vias, rails, macros, handle


def _spacing(tech_layer, width, length):
    """The layer's spacing for a shape this wide running this far beside another."""
    best = tech_layer.getSpacing()
    try:
        best = max(best, tech_layer.findV55Spacing(width, length))
    except Exception as e:                                  # an older database: the plain spacing
        print("[INFO] no spacing table read (%s); plain spacing used" % type(e).__name__)
    return best


def _rewrite_pins(odb, net, tech_layer, removed, added):
    """Take the removed pieces out of the net's pin and put the new stripes in."""
    removed = {(s.x1, s.y1, s.x2, s.y2) for s in removed}
    todo = [(s.x1, s.y1, s.x2, s.y2) for s in added]
    dropped = 0
    for bterm in net.getBTerms():
        for bpin in list(bterm.getBPins()):
            boxes = [(b.getTechLayer(), (b.xMin(), b.yMin(), b.xMax(), b.yMax())) for b in bpin.getBoxes()]
            keep = [(lay, r) for lay, r in boxes if not (lay.getName() == tech_layer.getName() and r in removed)]
            if len(keep) == len(boxes):
                continue
            dropped += len(boxes) - len(keep)
            status = bpin.getPlacementStatus()
            _static(odb, "dbBPin", "destroy")(bpin)
            new = _static(odb, "dbBPin", "create")(bterm)
            for lay, r in keep:
                _static(odb, "dbBox", "create")(new, lay, *r)
            for r in todo:
                _static(odb, "dbBox", "create")(new, tech_layer, *r)
            todo = []
            new.setPlacementStatus(status)
    if dropped != len(removed) or todo:
        raise StripeError("%s: %d of %d cut pieces were pin shapes and %d new stripes found no pin"
                          % (net.getName(), dropped, len(removed), len(todo)))


def apply(odb, block, extra=()):
    """`extra`: ["NET x", ...] with x the centre of a column in microns."""
    nets, layer, stripes, vias, rails, macros, handle = _scene(block)
    tech_layer = handle["layer"]
    dbu = block.getDbUnitsPerMicron()
    um = lambda v: "%.3f" % (v / dbu)
    print("[INFO] grid layer %s; %d stripes, %d vias, %d rails; %d macros"
          % (layer, len(stripes), len(vias), len(rails), len(macros)))
    widest = max([p.x2 - p.x1 for m in macros for p in m.pins if p.net] or [0])
    longest = max([s.y2 - s.y1 for s in stripes] or [0])
    spacing = _spacing(tech_layer, widest, longest)
    reach = max([s.x2 - s.x1 for s in stripes] or [0]) * 8          # further than any halo pdngen keeps
    print("[INFO] spacing kept between nets on %s: %s um" % (layer, um(spacing)))
    asked = []
    for e in extra:
        net, x = e.split()
        asked.append((net, int(round(float(x) * dbu))))
    p = plan(stripes, vias, rails, macros, spacing, reach, asked)
    for note in p.notes:
        print("[INFO] " + note + " (database units, %d to the micron)" % dbu)

    for net_name, net in sorted(nets.items()):
        gone = [s for s in p.remove if s.net == net_name]
        new = [s for s in p.add if s.net == net_name]
        mine = [(v, nx) for v, nx in p.moved_vias if v.net == net_name]
        if not gone and not new:
            continue
        create, destroy = _static(odb, "dbSBox", "create"), _static(odb, "dbSBox", "destroy")
        swire = None
        for s in gone:
            for sw, box, _ in handle[("stripe", s)]:
                swire = sw
                destroy(box)
        by_name = {}
        for v, nx in mine:
            if v.x is None:
                continue
            for sw, box, via in handle[("via", v)]:
                by_name[v.name] = (sw, via)
                destroy(box)
                create(sw, via, nx, v.y, "STRIPE")
        for v, nx in mine:                                      # the stripes asked for by name: vias like the moved ones
            if v.x is None:
                sw, via = by_name[v.name]
                create(sw, via, nx, v.y, "STRIPE")
        for s in new:
            create(swire, tech_layer, s.x1, s.y1, s.x2, s.y2, "STRIPE")
        _rewrite_pins(odb, net, tech_layer, gone, new)
        print("[INFO] %s: %d cut pieces removed, %d stripes of full height added at x = %s um, %d vias moved"
              % (net_name, len(gone), len(new),
                 ", ".join(um((s.x1 + s.x2) // 2) for s in sorted(new)), sum(1 for v, nx in mine if v.x is not None))
              + (", %d vias added for the stripes asked for" % sum(1 for v, nx in mine if v.x is None)
                 if any(v.x is None for v, nx in mine) else ""))
    for m in macros:
        for name, net in sorted({(q.name, q.net) for q in m.pins if q.net}):
            n = len({(s.x1, s.x2) for s in p.add if s.net == net
                     and any(q.name == name and _gap(s.x1, s.x2, q.x1, q.x2) < 0 for q in m.pins)})
            print("[INFO] %s: pin %s has %d %s stripes on its columns" % (m.name, name, n, net))
    return p


def main():
    import odb
    from reader import click_odb, click

    @click.command()
    @click.option("--more", "more", multiple=True, help='one more stripe: "NET x", x the centre of a column in microns')
    @click_odb
    def run(reader, more):
        try:
            apply(odb, reader.block, more)
        except StripeError as e:
            print("[ERROR] %s" % e, file=sys.stderr)
            sys.exit(1)

    run()


if __name__ == "__main__":
    main()
