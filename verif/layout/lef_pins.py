#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The chip's outline file (LEF) says where its pins are. Is that so in the
layout (GDS) that will be manufactured?

    lef_pins.py LEF GDS DEF        (needs the klayout module)

- On every layer the pins of the LEF and the top level's pin shapes in the
  GDS cover the same area, exactly.
- Metal lies under all of it.
- Every pin's name stands in the GDS as a label on that pin.
- Every rectangle of a supply pin lies on a wire of the same supply in the
  routed layout (DEF). The GDS has one label for each supply, which would not
  notice two stripes with their names exchanged.

Then the check is tried on two wrong copies of the LEF, one with a supply
stripe moved by 5 nm and one with two supply stripes exchanged. It must
refuse both."""
import copy
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from macro_supply import _inside, supply_shapes  # noqa: E402

LAYERS = {"Metal1": 8, "Metal2": 10, "Metal3": 30, "Metal4": 50, "TopMetal1": 126}
METAL, PIN, LABEL = 0, 2, 25                # GDS datatypes of the process
SUPPLIES = ("VPWR", "VGND")


def read_lef(text):
    """{pin: [(layer, (x0, y0, x1, y1)), ...]}"""
    pins = {}
    for found in re.finditer(r"^\s*PIN (\S+)$(.*?)^\s*END \1\s*$", text, re.S | re.M):
        layer, rects = None, []
        for line in found[2].splitlines():
            word = line.split()
            if word[:1] == ["LAYER"]:
                layer = word[1]
            elif word[:1] == ["RECT"]:
                rects.append((layer, tuple(float(x) for x in word[1:5])))
            elif word[:1] == ["POLYGON"]:
                raise ValueError("a pin with a polygon: %s" % found[1])
        pins[found[1]] = rects
    return pins


class Layout:
    def __init__(self, path):
        import klayout.db as kdb
        self.k, self.layout = kdb, kdb.Layout()
        self.layout.read(path)
        (self.top,) = self.layout.top_cells()

    def region(self, layer, datatype, whole):
        index = self.layout.find_layer(LAYERS[layer], datatype)
        if index is None:
            return self.k.Region()
        shapes = self.top.begin_shapes_rec(index) if whole else self.top.shapes(index)
        return self.k.Region(shapes).merged()

    def boxes(self, rects):
        out = self.k.Region()
        for r in rects:
            out.insert(self.k.DBox(*r).to_itype(self.layout.dbu))
        return out.merged()

    def labels(self):
        dbu = self.layout.dbu
        for layer, number in LAYERS.items():
            index = self.layout.find_layer(number, LABEL)
            for shape in ([] if index is None else self.top.shapes(index).each()):
                if shape.is_text():
                    at = shape.text.trans.disp
                    yield layer, shape.text_string, (at.x * dbu, at.y * dbu)


def faults(pins, layout, wires):
    bad = []
    for name in SUPPLIES:
        if not pins.get(name):
            bad.append("no supply pin " + name)
    used = {layer for rects in pins.values() for layer, _ in rects}
    for layer in LAYERS:
        lef = layout.boxes(r for rects in pins.values() for l, r in rects if l == layer)
        if not (lef ^ layout.region(layer, PIN, whole=False)).is_empty():
            bad.append("%s: the pins of the LEF and of the GDS differ" % layer)
        if layer in used and not (lef - layout.region(layer, METAL, whole=True)).is_empty():
            bad.append("%s: a pin of the LEF without metal" % layer)
    if used - set(LAYERS):
        bad.append("a pin on %s" % ", ".join(sorted(used - set(LAYERS))))
    named = set()
    for layer, text, (x, y) in layout.labels():
        on = {pin for pin, rects in pins.items() for l, r in rects
              if l == layer and r[0] <= x <= r[2] and r[1] <= y <= r[3]}
        if on != {text}:
            bad.append("the label %s stands on %s" % (text, ", ".join(sorted(on)) or "no pin"))
        named.add(text)
    if named != set(pins):
        bad.append("pins without a label: %s" % ", ".join(sorted(set(pins) - named)))
    for name in SUPPLIES:
        for layer, rect in pins.get(name, []):
            if not any(l == layer and _inside(rect, wire) for l, wire in wires[name]):
                bad.append("%s: the LEF's %s is on no %s wire" % (name, rect, name))
    return bad


def main(lef, gds, routed):
    pins, layout = read_lef(Path(lef).read_text()), Layout(gds)
    text = Path(routed).read_text()
    wires = {name: [(layer, rect) for layer, rect, via in supply_shapes(text, name) if not via] for name in SUPPLIES}
    bad = faults(pins, layout, wires)
    print("%d pins, %s" % (len(pins), ", ".join("%s with %d rectangles" % (n, len(pins.get(n, []))) for n in SUPPLIES)))
    for line in bad:
        print("FAIL", line)
    if bad:
        return 1
    print("PASS the pins of the LEF are the pins of the GDS")

    moved = copy.deepcopy(pins)
    layer, (x0, y0, x1, y1) = moved["VPWR"][0]
    moved["VPWR"][0] = layer, (x0 + .005, y0, x1 + .005, y1)
    exchanged = copy.deepcopy(pins)
    exchanged["VPWR"][0], exchanged["VGND"][0] = exchanged["VGND"][0], exchanged["VPWR"][0]
    for what, wrong in (("a stripe moved by 5 nm", moved), ("two stripes exchanged", exchanged)):
        found = faults(wrong, layout, wires)
        if not found:
            print("FAIL the check did not notice", what)
            return 1
        print("PASS refused with %s: %s" % (what, found[0]))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
