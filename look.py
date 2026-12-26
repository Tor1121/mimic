"""Print the routing violations of a stopped build and the cells around them."""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
steps = sorted({p.parent for p in root.rglob("*") if p.is_file()})
print("\n".join(str(s) for s in steps if "rout" in s.name or "split" in s.name.lower() or "repair" in s.name)[:3000])
for p in sorted(root.rglob("46-*/**/*")):
    print(p.relative_to(root), p.stat().st_size)
drcs = [p for p in root.rglob("46-*/**/*") if p.is_file() and "drc" in p.name.lower()]
for p in drcs:
    print("=====", p, p.stat().st_size)
    print(p.read_text()[:3000])
defs = sorted(root.rglob("46-*/**/*.def")) + sorted(root.rglob("*globalrouting*/*.def"))
print("defs", defs)
boxes = [tuple(map(float, m)) for p in drcs for m in
         re.findall(r"bbox = \(([\d.]+), ([\d.]+)\) - \(([\d.]+), ([\d.]+)\)", p.read_text())]
if defs and boxes:
    text = defs[0].read_text()
    unit = int(re.search(r"UNITS DISTANCE MICRONS (\d+)", text)[1])
    cells = re.findall(r"^\s*- (\S+) (\S+) .*?\+ (?:PLACED|FIXED) \( (-?\d+) (-?\d+) \) (\w+)", text, re.M)
    print(len(cells), "cells, unit", unit)
    for x1, y1, x2, y2 in sorted(set(boxes)):
        print("--- near", x1, y1, x2, y2)
        for name, kind, x, y, way in cells:
            x, y = int(x) / unit, int(y) / unit
            if x1 - 14 < x < x2 + 4 and y1 - 8 < y < y2 + 4:
                print(f"{x:9.2f} {y:9.2f} {way:3} {kind:28} {name}")
