# SPDX-License-Identifier: Apache-2.0
"""Run at the staged chip root with PYTHONPATH=. and the build's PDK_ROOT."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import klayout.db as k

from verif.layout.macro_supply import make_map

name = "RM_IHPSG13_1P_1024x32_c2_bm_bist"
sram = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram"
lef = sram / f"lef/{name}.lef"
gds = sram / f"gds/{name}.gds"
actual = make_map(str(lef), str(gds))
if actual != json.loads(Path(f"verif/layout/{name}.supply.json").read_text()):
    raise ValueError("Supply map does not match build inputs")
# Inspect the original supply rectangles without generating another LEF.
columns = {}
for rects in actual["pins"].values():
    for x1, y1, x2, y2 in rects:
        columns.setdefault((x1, x2), []).append((y1, y2))
gaps = []
for (x1, x2), spans in sorted(columns.items()):
    spans.sort()
    for (_, low), (high, _) in zip(spans, spans[1:]):
        if high > low:
            gaps.append((x1, low, x2, high))
if len(gaps) != 32:
    raise ValueError("Expected 32 supply gaps")


def occupied(path):
    layout = k.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    layer = layout.find_layer(50, 0)
    if layer is None or top.name != name:
        raise ValueError("Missing Metal4 or wrong macro")
    metal = k.Region(top.begin_shapes_rec(layer))
    return [i for i, gap in enumerate(gaps, 1)
            if not (metal & k.Region(k.DBox(*gap).to_itype(layout.dbu))).is_empty()]


if occupied(gds):
    raise ValueError("Metal4 in a supply gap")
layout = k.Layout()
layout.read(str(gds))
top = layout.top_cell()
m4 = layout.find_layer(50, 0)
with TemporaryDirectory() as tmp:
    copy = Path(tmp) / "control.gds"
    for i, gap in enumerate(gaps, 1):
        c = k.DBox(*gap).to_itype(layout.dbu).center()
        shape = top.shapes(m4).insert(k.Box(c.x-50, c.y-50, c.x+50, c.y+50))
        layout.write(str(copy))
        shape.delete()
        if occupied(copy) != [i]:
            raise ValueError(f"Failed to identify contamination at gap {i}")
        print(i, gap, "empty, control rejected")
print(actual["lef_sha256"], actual["gds_sha256"])
