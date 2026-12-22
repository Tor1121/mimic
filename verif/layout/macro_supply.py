#!/usr/bin/env python3
"""The supply over a memory macro, checked on real shapes.

The flow's power-grid analysis (OpenROAD PSM) calls a supply stripe that
runs over a macro a short wherever the macro's abstract (LEF) marks the
layer as occupied. The abstract marks more than is there. This check asks
the same question of the macro's layout (GDS):

  every shape of VPWR or VGND on the stripe layer over a macro
    - may lie on the macro's own supply columns of the same net,
    - may lie over empty space,
    - keeps the layer's spacing from every other shape of the macro on
      that layer,
  and no supply shape on any other layer lies over a macro.

    macro_supply.py map LEF GDS > NAME.supply.json     (needs the klayout module)
    macro_supply.py check DEF NAME.supply.json [...]   (plain Python)

Two more of the flow's checks report the macro and not the chip, and each
has an exact question in its place here (the owner's decision of December
9; docs/store-study.md):

    macro_supply.py drc DEF MAGIC_REPORT NAME.supply.json [...]
        Magic's design-rule check does not know every rule the process
        has for memory cells and reports the macro's own layout. Every
        box of its report must lie inside a macro's outline, and no rule
        reported there may be one of the stripe layer, the one layer on
        which the chip has shapes over a macro.

    macro_supply.py overlaps DEF FEEDBACK NAME.supply.json [...]
        Magic's extraction calls a stripe over the abstract's blockage an
        illegal overlap. Every entry must be of that kind, lie inside one
        supply stripe over a macro, and touch no real shape of the macro.

`map` writes down what the two files say: the macro's size, its supply pins
from the LEF and every shape of the stripe layer from the GDS, with the
files' SHA-256. `check` reads a routed DEF. The map is kept in the
repository so that the check runs anywhere; the build makes it again from
the process's own files and compares (`map --verify`).
"""
import hashlib
import json
import re
import sys

# sg13cmos5l: Metal4 is layer 50/0. Its spacing is 0.21 um between narrow
# shapes and 0.24 um beside a shape 0.39 um wide or more that runs along
# for more than 1 um, which every supply stripe is (the process's
# technology file, the spacing table of Metal4). From 10 um of width the
# table asks 0.60 um; `check` refuses a stripe that wide.
LAYER, GDS_LAYER, SPACING, WIDE = "Metal4", (50, 0), 0.24, 10.0
# The macro's metal from the bottom up, with the vias between: what joins
# one supply column to another inside it.
STACK = [(8, 0), (19, 0), (10, 0), (29, 0), (30, 0), (49, 0), (50, 0)]     # Metal1 Via1 Metal2 Via2 Metal3 Via3 Metal4
GROUPS = {"VPWR": ("VDD!", "VDDARRAY!"), "VGND": ("VSS!",)}


def _sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def make_map(lef_path, gds_path):
    import klayout.db as k
    lef = open(lef_path).read()
    name = re.search(r"MACRO (\S+)", lef).group(1)
    w, h = map(float, re.search(r"SIZE ([\d.]+) BY ([\d.]+)", lef).groups())
    pins = {}
    for pin, body in re.findall(r"PIN (\S+)(.*?)END \1", lef, re.S):
        if pin in sum(GROUPS.values(), ()):
            for layer, rects in re.findall(r"LAYER (\w+) ;((?:\s*RECT [^;]+;)+)", body):
                assert layer == LAYER, (pin, layer)
                pins.setdefault(pin, []).extend([float(v) for v in r.split()] for r in re.findall(r"RECT ([^;]+);", rects))
    ly = k.Layout()
    ly.read(gds_path)
    top = ly.top_cell()
    assert top.name == name, (top.name, name)
    index = {(ly.get_info(i).layer, ly.get_info(i).datatype): i for i in ly.layer_indexes()}
    region = k.Region(top.begin_shapes_rec(index[GDS_LAYER]))
    region.merge()
    shapes = []
    for p in region.each():
        assert p.is_box(), "a shape of the stripe layer that is not a rectangle: the check would have to learn polygons"
        b = p.bbox()
        shapes.append([round(v * ly.dbu, 3) for v in (b.left, b.bottom, b.right, b.top)])
    return {"macro": name, "size": [w, h], "layer": LAYER, "spacing": SPACING, "pins": pins, "shapes": sorted(shapes),
            "islands": _islands(gds_path, pins),
            "lef_sha256": _sha(lef_path), "gds_sha256": _sha(gds_path)}


def _islands(gds_path, pins):
    """Which shapes of each supply pin the macro joins with its own metal.

    The abstract gives a supply pin as many separate columns, and the
    comparison of layout with circuit sees the macro only as a box with
    named pins: it cannot tell whether a column that no stripe touches is
    fed from one that a stripe does touch. This traces it in the macro's
    layout, through Metal1 to Metal4 and the vias between. The result, for
    each pin, is a list of islands; an island is a list of numbers of the
    pin's shapes (in the order of "pins") that are one piece of metal.
    """
    import klayout.db as k
    ly = k.Layout()
    ly.read(gds_path)
    top = ly.top_cell()
    top.flatten(True)
    l2n = k.LayoutToNetlist(k.RecursiveShapeIterator(ly, top, []))
    layers = [l2n.make_layer(ly.layer(*ld), "l%d_%d" % ld) for ld in STACK]
    for layer in layers:
        l2n.connect(layer)
    for below, above in zip(layers, layers[1:]):
        l2n.connect(below, above)
    l2n.extract_netlist()
    out = {}
    for pin, rects in pins.items():
        groups = {}
        for i, r in enumerate(rects):
            net = l2n.probe_net(layers[-1], k.DPoint((r[0] + r[2]) / 2, (r[1] + r[3]) / 2))
            assert net is not None, "no metal under a shape of pin %s" % pin
            groups.setdefault(net.cluster_id, []).append(i)
        out[pin] = sorted(groups.values())
    return out


def _place(rect, size, origin, orient):
    """A rectangle of the macro in the chip's coordinates."""
    x0, y0, x1, y1 = rect
    w, h = size
    if orient in ("FS", "MX"):
        y0, y1 = h - y1, h - y0
    elif orient in ("FN", "MY"):
        x0, x1 = w - x1, w - x0
    elif orient in ("S", "R180"):
        x0, x1, y0, y1 = w - x1, w - x0, h - y1, h - y0
    elif orient not in ("N", "R0"):
        raise ValueError("orientation %s: the macro's columns would not run along the stripes" % orient)
    return (x0 + origin[0], y0 + origin[1], x1 + origin[0], y1 + origin[1])


def _gap(a, b):
    """Distance between two rectangles; negative or zero if they touch or overlap."""
    dx = max(a[0] - b[2], b[0] - a[2])
    dy = max(a[1] - b[3], b[1] - a[3])
    if dx <= 0 and dy <= 0:
        return 0.0 if (dx == 0 or dy == 0) else -1.0
    return (max(dx, 0) ** 2 + max(dy, 0) ** 2) ** 0.5


def supply_shapes(def_text, net):
    """(layer, rectangle) of every wire of a special net; vias as their point."""
    dbu = int(re.search(r"UNITS DISTANCE MICRONS (\d+)", def_text).group(1))
    sn = def_text[def_text.index("SPECIALNETS"):def_text.index("END SPECIALNETS")]
    m = re.search(r"- " + net + r"\b(.*?);", sn, re.S)
    out = []
    if not m:
        return out
    for layer, w, x0, y0, x1, y1, via in re.findall(
            r"(?:ROUTED|NEW) (\w+) (\d+) \+ SHAPE \w+ \( (-?\d+) (-?\d+) \)(?: \( (-?\d+|\*) (-?\d+|\*) \))?(?: (\w+))?", m.group(1)):
        x0, y0, w = int(x0) / dbu, int(y0) / dbu, int(w) / dbu
        if not x1:                                   # a via: its stack is named, its place is a point
            out.append((layer, (x0, y0, x0, y0), via))
            continue
        x1 = x0 if x1 == "*" else int(x1) / dbu
        y1 = y0 if y1 == "*" else int(y1) / dbu
        if x0 == x1:
            out.append((layer, (x0 - w / 2, min(y0, y1), x0 + w / 2, max(y0, y1)), ""))
        else:
            out.append((layer, (min(x0, x1), y0 - w / 2, max(x0, x1), y0 + w / 2), ""))
    return out


def placed_macros(def_text, maps):
    """(instance, map, origin, orientation) of every macro with a map, and
    the names of memory macros that have none."""
    dbu = int(re.search(r"UNITS DISTANCE MICRONS (\d+)", def_text).group(1))
    by_name = {m["macro"]: m for m in maps}
    comps = re.findall(r"- (\S+) (\S+)[^;]*?(?:FIXED|PLACED) \( (-?\d+) (-?\d+) \) (\w+)", def_text[def_text.index("COMPONENTS"):def_text.index("END COMPONENTS")])
    macros = [(inst, by_name[master], (int(x) / dbu, int(y) / dbu), o) for inst, master, x, y, o in comps if master in by_name]
    unknown = sorted({master for _, master, *_ in comps if master.startswith("RM_IHPSG13") and master not in by_name})
    return macros, unknown


def _inside(inner, outer, slack=1e-6):
    return (outer[0] - slack <= inner[0] and inner[2] <= outer[2] + slack
            and outer[1] - slack <= inner[1] and inner[3] <= outer[3] + slack)


def magic_drc(def_text, maps, report):
    """Magic's design-rule report against the macros' outlines."""
    macros, unknown = placed_macros(def_text, maps)
    bad, seen = (["no map for the macro(s) %s" % ", ".join(unknown)] if unknown else []), []
    outlines = [(inst, _place((0, 0, *m["size"]), m["size"], origin, orient), m) for inst, m, origin, orient in macros]
    rules, rule, lines = {}, None, report.splitlines()
    for i, line in enumerate(lines):
        m = re.fullmatch(r"\s*(-?[\d.]+)um\s+(-?[\d.]+)um\s+(-?[\d.]+)um\s+(-?[\d.]+)um\s*", line)
        if m:
            if rule is None:
                bad.append("a box before any rule in Magic's report: %s" % line.strip())
                continue
            rules[rule].append(tuple(float(v) for v in m.groups()))
        elif line.strip() and not set(line.strip()) <= {"-"} and not line.startswith("["):
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if nxt and set(nxt) <= {"-"}:
                rule = line.strip()
                rules.setdefault(rule, [])
    total = sum(len(b) for b in rules.values())
    said = re.search(r"\[INFO\] COUNT: (\d+)", report)
    if said is None or int(said.group(1)) != total:
        bad.append("Magic's report says %s errors and %d boxes were read from it" % (said.group(1) if said else "nothing of", total))
    outside = 0
    for rule, boxes in rules.items():
        stray = [b for b in boxes if not any(_inside(b, o) for _, o, _ in outlines)]
        outside += len(stray)
        for b in stray[:5]:
            bad.append("outside every macro: \"%s\" at (%.3f, %.3f) to (%.3f, %.3f)" % (rule, *b))
        if len(stray) > 5:
            bad.append("... and %d more of \"%s\" outside every macro" % (len(stray) - 5, rule))
        layers = {m["layer"] for _, _, m in outlines} or {LAYER}
        if boxes and any(re.search(r"\b(%s|M%s)\b" % (name, name[-1]), rule) for name in layers):
            bad.append("%d errors of a rule of the stripe layer, on which the chip has shapes over the macro: \"%s\"" % (len(boxes), rule))
    seen.append("Magic's report: %d boxes under %d rules, %d inside a macro's outline, %d outside"
                % (total, sum(1 for b in rules.values() if b), total - outside, outside))
    for rule, boxes in sorted(rules.items(), key=lambda kv: -len(kv[1])):
        if boxes:
            seen.append("%8d  %s" % (len(boxes), rule))
    return bad, seen


def overlaps(def_text, maps, feedback, unit=0.005):
    """The entries of Magic's extraction (`feedback.txt`; its boxes are in
    Magic's own units of 5 nm) against the supply stripes over the macros."""
    macros, unknown = placed_macros(def_text, maps)
    bad, seen = (["no map for the macro(s) %s" % ", ".join(unknown)] if unknown else []), []
    entries = re.findall(r"box (-?\d+) (-?\d+) (-?\d+) (-?\d+)\s*\n\s*feedback add \"([^\"]*)\"", feedback)
    if len(entries) != feedback.count("feedback add"):
        bad.append("%d entries in the feedback file, %d of them read" % (feedback.count("feedback add"), len(entries)))
    stripes = [(net, rect) for net in GROUPS for layer, rect, via in supply_shapes(def_text, net) if layer == LAYER and not via]
    short = "m" + LAYER[-1]                                     # Magic's name for Metal4 is metal4, and obsm4 for its blockage
    crossed = set()
    for *box, text in entries:
        box = tuple(int(v) * unit for v in box)
        where = "(%.3f, %.3f) to (%.3f, %.3f)" % box
        if text != "Illegal overlap between obs%s and metal%s (types do not connect)" % (short, short[1:]):
            bad.append("an entry of another kind: \"%s\" at %s" % (text, where))
            continue
        home = [(inst, m, origin, orient) for inst, m, origin, orient in macros
                if _inside(box, _place((0, 0, *m["size"]), m["size"], origin, orient))]
        if not home:
            bad.append("an overlap outside every macro at %s" % where)
            continue
        inst, m, origin, orient = home[0]
        on = [(net, rect) for net, rect in stripes if _inside(box, rect)]
        if not on:
            bad.append("%s: an overlap at %s that is not inside one supply stripe" % (inst, where))
            continue
        real = [_place(r, m["size"], origin, orient) for r in m["shapes"]]
        # mirroring can part coincident edges by a rounding error
        if any(_gap(box, shape) <= 1e-6 for shape in real):
            bad.append("%s: an overlap at %s on a real shape of the macro" % (inst, where))
            continue
        crossed.add((inst, on[0]))
    seen.append("%d overlap entries, on %d stretches of supply stripe over a macro's blockage where its layout is empty"
                % (len(entries), len(crossed)))
    return bad, seen


def check(def_text, maps):
    """Returns (list of findings, list of things counted). No findings: passed."""
    bad, seen = [], []
    macros, unknown = placed_macros(def_text, maps)
    if unknown:
        bad.append("no map for the macro(s) %s" % ", ".join(unknown))
    for inst, m, origin, orient in macros:
        box = _place((0, 0, *m["size"]), m["size"], origin, orient)
        pin_of = {}
        for pin, rects in m["pins"].items():
            for r in rects:
                pin_of[tuple(round(v, 3) for v in _place(r, m["size"], origin, orient))] = pin
        real = [tuple(round(v, 3) for v in _place(r, m["size"], origin, orient)) for r in m["shapes"]]
        crossings = on_columns = 0
        for net, own in GROUPS.items():
            for layer, rect, via in supply_shapes(def_text, net):
                if _gap(rect, box) > 0 or (rect[2] <= box[0] or rect[0] >= box[2] or rect[3] <= box[1] or rect[1] >= box[3]):
                    continue                          # not over this macro
                if layer != m["layer"] or via:
                    bad.append("%s: a %s shape of %s on %s over the macro at (%.3f, %.3f)" % (inst, "via" if via else "wire", net, layer, rect[0], rect[1]))
                    continue
                touched = []
                for shape in real:
                    pin = pin_of.get(shape)
                    g = _gap(rect, shape)
                    if pin in own:
                        if g <= 0:
                            touched.append(shape)
                    elif g < m["spacing"] - 1e-9:
                        what = "the macro's %s column" % pin if pin else "a shape of the macro that is no supply column"
                        bad.append("%s: %s at x %.3f..%.3f is %s %s at x %.3f..%.3f"
                                   % (inst, net, rect[0], rect[2], "on" if g <= 0 else "%.3f um from" % g, what, shape[0], shape[2]))
                if touched:
                    on_columns += 1
                    covered = sorted((max(s[1], rect[1]), min(s[3], rect[3])) for s in touched if s[0] <= rect[0] + 1e-9 and s[2] >= rect[2] - 1e-9)
                    y, pieces = max(rect[1], box[1]), 0
                    for lo, hi in covered:
                        if lo > y + 1e-9:
                            pieces += 1
                        y = max(y, hi)
                    if y < min(rect[3], box[3]) - 1e-9:
                        pieces += 1
                    crossings += pieces
        for pin in sum(GROUPS.values(), ()):
            if pin not in m["pins"]:
                continue
            stripes = [rect for net, own in GROUPS.items() if pin in own
                       for layer, rect, via in supply_shapes(def_text, net) if layer == m["layer"] and not via]
            for rect in stripes:
                if rect[2] - rect[0] >= WIDE and _gap(rect, box) <= 0:
                    bad.append("%s: a stripe %.2f um wide over the macro; the spacing checked here is for one under %.0f um"
                               % (inst, rect[2] - rect[0], WIDE))
            if "islands" not in m:
                bad.append("%s: the map does not say which columns the macro joins inside; make it again" % inst)
                continue
            # A column no stripe touches is fed through the macro's own metal, from
            # a column a stripe does touch. So every island needs a stripe.
            for island in m["islands"][pin]:
                shapes = [_place(m["pins"][pin][i], m["size"], origin, orient) for i in island]
                if not any(_gap(rect, shape) <= 0 for rect in stripes for shape in shapes):
                    bad.append("%s: no stripe on any of %d %s columns that the macro joins to no other (x %.3f first)"
                               % (inst, len(island), pin, min(s[0] for s in shapes)))
        seen.append("%s (%s at %.2f, %.2f, %s): %d supply stripes on its columns, %d stretches of stripe over empty space"
                    % (inst, m["macro"], origin[0], origin[1], orient, on_columns, crossings))
    if not macros:
        seen.append("no memory macro in this layout")
    return bad, seen


def main(argv):
    if argv[:1] == ["map"]:
        verify = "--verify" in argv
        args = [a for a in argv[1:] if a != "--verify"]
        made = make_map(args[0], args[1])
        if verify:
            kept = json.load(open(args[2]))
            if made != kept:
                sys.exit("the map in the repository is not what %s and %s say" % (args[0], args[1]))
            print("the map is what the process's files say:", args[2])
        else:
            json.dump(made, sys.stdout, indent=1)
            print()
        return
    if argv[:1] in (["drc"], ["overlaps"]) and len(argv) >= 4:
        maps = [json.load(open(p)) for p in argv[3:]]
        bad, seen = (magic_drc if argv[0] == "drc" else overlaps)(open(argv[1]).read(), maps, open(argv[2], errors="replace").read())
        for line in seen:
            print(line)
        for line in bad:
            print("FAIL:", line)
        sys.exit(1 if bad else 0)
    if argv[:1] == ["check"] and len(argv) >= 3:
        bad, seen = check(open(argv[1]).read(), [json.load(open(p)) for p in argv[2:]])
        for line in seen:
            print(line)
        for line in bad:
            print("FAIL:", line)
        sys.exit(1 if bad else 0)
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
