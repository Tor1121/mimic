#!/usr/bin/env python3
"""EXPERIMENT. A copy of a memory macro's abstract (LEF) that does not call
the gaps in its supply columns occupied.

Most supply columns of IHP's SRAM are in two pieces on Metal4, one for the
logic (VDD!) and one for the memory cells (VDDARRAY!), with a gap of 6.64 um
between them. The abstract marks a band across that gap as an obstruction on
Metal4. The layout has no Metal4 there (verif/layout/macro_supply.py reads
the layout and keeps its Metal4 shapes in the macro's map). A power stripe
of the chip that runs on such a column crosses the band, and three of the
flow's checks then report a short or an overlap that is not in the layout.

This writes the abstract again with exactly this change: from every Metal4
obstruction, the part that lies in such a gap is cut out, as wide as the
column and the clearance the abstract itself keeps beside its columns.
Every other line of the file is copied as it is.

It refuses, and writes nothing, unless
  - every piece it cuts away is free of Metal4 in the layout (the map's
    shapes; whether a stripe there keeps the layer's spacing from the
    macro's metal is macro_supply.py's question, asked of the routed
    layout as before), and
  - the pins, and the obstructions of every other layer, are untouched
    (true by construction: only RECT lines of the Metal4 obstruction that
    reach into a gap are rewritten).

The idea of handing the flow a trimmed abstract is another entry's; this
file is this project's own, written from the idea and the LEF format.

    trim_macro_lef.py IN.lef MAP.supply.json OUT.lef
"""
import hashlib
import json
import re
import sys

SUPPLY = ("VDD!", "VDDARRAY!", "VSS!")
RECT = re.compile(r"^(\s*)RECT\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s*;\s*$")


class TrimError(Exception):
    pass


def num(x):
    return ("%.3f" % x).rstrip("0").rstrip(".")


def gaps(pins, tol=1e-6):
    """The gaps between two pieces of one supply column: (x1, y1, x2, y2)."""
    cols = {}
    for rects in pins.values():
        for x1, y1, x2, y2 in rects:
            cols.setdefault((round(x1, 3), round(x2, 3)), []).append((y1, y2))
    out = []
    for (x1, x2), spans in sorted(cols.items()):
        spans.sort()
        for (_, top), (bottom, _) in zip(spans, spans[1:]):
            if bottom - top > tol:
                out.append((x1, top, x2, bottom))
    return out


def clearance(obs, pins):
    """How far the abstract's own obstructions stay from its supply columns
    sideways: the smallest distance from a column's edge to an obstruction
    beside it that is as tall as the column."""
    best = None
    for rects in pins.values():
        for x1, y1, x2, y2 in rects:
            for ox1, oy1, ox2, oy2 in obs:
                if oy1 <= y1 and oy2 >= y2:
                    for d in (x1 - ox2, ox1 - x2):
                        if d >= 0 and (best is None or d < best):
                            best = d
    if best is None:
        raise TrimError("no obstruction stands beside a supply column: cannot tell the clearance")
    return best


def cut(rect, hole):
    """`rect` without `hole` (which spans the rectangle's whole height, or
    the rectangle is left alone): the pieces left and right of it."""
    x1, y1, x2, y2 = rect
    hx1, hy1, hx2, hy2 = hole
    if hx2 <= x1 or hx1 >= x2 or hy2 <= y1 or hy1 >= y2:
        return [rect]
    if y1 < hy1 or y2 > hy2:
        raise TrimError("obstruction %s reaches into a gap and beyond it: not a case this tool knows" % (rect,))
    out = []
    if x1 < hx1:
        out.append((x1, y1, hx1, y2))
    if hx2 < x2:
        out.append((hx2, y1, x2, y2))
    return out


def trim(lef_text, macro_map):
    """(new text, the pieces cut away). Raises TrimError."""
    layer = macro_map["layer"]
    pins = {k: v for k, v in macro_map["pins"].items() if k in SUPPLY}
    lines = lef_text.split("\n")
    # the Metal4 part of the OBS section
    start = next((i for i, l in enumerate(lines) if l.strip() == "OBS"), None)
    if start is None:
        raise TrimError("no OBS section")
    first = last = None
    for i in range(start + 1, len(lines)):
        t = lines[i].split()
        if t[:1] == ["LAYER"]:
            if first is not None:
                last = i
                break
            if t[1] == layer:
                first = i + 1
        elif t[:1] == ["END"]:
            last = i
            break
    if first is None or last is None:
        raise TrimError("no %s obstruction" % layer)
    obs = []
    for i in range(first, last):
        m = RECT.match(lines[i])
        if not m:
            raise TrimError("a line of the %s obstruction that is not a RECT: %r" % (layer, lines[i]))
        obs.append(tuple(float(m.group(k)) for k in (2, 3, 4, 5)))
    side = clearance(obs, pins)
    holes = [(x1 - side, y1, x2 + side, y2) for x1, y1, x2, y2 in gaps(pins)]
    if not holes:
        raise TrimError("no supply column of this macro has a gap")
    out, removed = [], []
    for i in range(first, last):
        indent = RECT.match(lines[i]).group(1)
        pieces = [obs[i - first]]
        for hole in holes:
            nxt = []
            for p in pieces:
                kept = cut(p, hole)
                if kept != [p]:
                    removed.append((max(p[0], hole[0]), p[1], min(p[2], hole[2]), p[3]))
                nxt += kept
            pieces = nxt
        if pieces == [obs[i - first]]:
            out.append(lines[i])                    # untouched: copied as it is
        else:
            out += ["%sRECT %s ;" % (indent, " ".join(num(v) for v in p)) for p in pieces]
    if not removed:
        raise TrimError("nothing to cut: no obstruction reaches into a gap")
    # every piece cut away must be empty in the layout
    for x1, y1, x2, y2 in removed:
        for sx1, sy1, sx2, sy2 in macro_map["shapes"]:
            if sx1 < x2 and sx2 > x1 and sy1 < y2 and sy2 > y1:
                raise TrimError("the layout has %s metal %s inside the piece %s" % (
                    layer, (sx1, sy1, sx2, sy2), (x1, y1, x2, y2)))
    return "\n".join(lines[:first] + out + lines[last:]), removed


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    text = open(argv[1]).read()
    try:
        new, removed = trim(text, json.load(open(argv[2])))
    except TrimError as e:
        sys.exit("trim_macro_lef: %s" % e)
    head = ("# A MODIFIED COPY of %s from IHP's open PDK (Apache License 2.0), made by\n"
            "# flow/trim_macro_lef.py of the Mimic project: %d pieces are cut out of the Metal4\n"
            "# obstruction, where it crosses the gaps in the supply columns and the layout has no\n"
            "# metal. Nothing else is changed. SHA-256 of the original: %s\n" % (
                argv[1].split("/")[-1], len(removed), hashlib.sha256(text.encode()).hexdigest()))
    open(argv[3], "w").write(head + new)
    print("%d pieces cut out of the obstruction, %.3f um^2 in all" % (
        len(removed), sum((x2 - x1) * (y2 - y1) for x1, y1, x2, y2 in removed)))


if __name__ == "__main__":
    main(sys.argv)
