#!/usr/bin/env python3
"""Compare the power grid of two layouts, shape by shape.

    flow/pdn_compare.py BEFORE.def AFTER.def

Prints, for VPWR and VGND, the pin shapes and the wires that only one of
the two has, and how many vias. Used by the trial job of explore.yaml to
see exactly what a power-grid step changed.
"""
import re, sys
def parse(path):
    """-> dict: units, die, pins{net: [(layer,x1,y1,x2,y2)]}, wires{net: set((layer,width,shape,x1,y1,x2,y2))}, vias{net:set((name,x,y))}"""
    txt = open(path).read()
    out = {"pins": {}, "wires": {}, "vias": {}, "rails": {}}
    pins = txt[txt.index("\nPINS "):txt.index("\nEND PINS")]
    for ent in re.split(r"\n\s+- ", pins)[1:]:
        name = ent.split()[0]
        m = re.search(r"\+ (?:FIXED|PLACED) \( (-?\d+) (-?\d+) \) (\w+)", ent)
        ox, oy, ori = int(m.group(1)), int(m.group(2)), m.group(3)
        rects = []
        for l, a, b, c, d in re.findall(r"\+ LAYER (\w+) \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)", ent):
            rects.append((l, ox+int(a), oy+int(b), ox+int(c), oy+int(d)))
        out["pins"][name] = (ori, sorted(rects))
    sn = txt[txt.index("\nSPECIALNETS "):txt.index("\nEND SPECIALNETS")]
    for ent in re.split(r"\n\s+- ", sn)[1:]:
        name = ent.split()[0]
        w, v = set(), set()
        for m in re.finditer(r"(?:ROUTED|NEW) (\w+) (\d+) \+ SHAPE (\w+) \( (-?\d+) (-?\d+) \) (?:\( (-?\d+|\*) (-?\d+|\*) \)|(\w+))", ent):
            l, wd, sh, x1, y1, x2, y2, via = m.groups()
            x1, y1 = int(x1), int(y1)
            if via:
                v.add((via, x1, y1))
            else:
                x2 = x1 if x2 == "*" else int(x2); y2 = y1 if y2 == "*" else int(y2)
                w.add((l, int(wd), sh, x1, y1, x2, y2))
        out["wires"][name] = w; out["vias"][name] = v
    return out
if __name__ == "__main__":
    a = parse(sys.argv[1]); b = parse(sys.argv[2])
    for net in ("VPWR", "VGND"):
        print("==", net, "pins", a["pins"][net][0], len(a["pins"][net][1]), "->", len(b["pins"][net][1]))
        pa, pb = set(a["pins"][net][1]), set(b["pins"][net][1])
        print(" pin rects removed:"); [print("   ", r) for r in sorted(pa-pb)]
        print(" pin rects added:"); [print("   ", r) for r in sorted(pb-pa)]
        wa, wb = a["wires"][net], b["wires"][net]
        print(" wires removed:"); [print("   ", r) for r in sorted(wa-wb)]
        print(" wires added:"); [print("   ", r) for r in sorted(wb-wa)]
        va, vb = a["vias"][net], b["vias"][net]
        print(" vias removed", len(va-vb), "added", len(vb-va))
        cols = {}
        for name, x, y in vb - va:
            cols.setdefault(x, []).append(y)
        for x in sorted(cols):
            print("    added at x =", x, ":", len(cols[x]), "vias, y from", min(cols[x]), "to", max(cols[x]))
