# SPDX-License-Identifier: Apache-2.0
"""Run at the staged chip root with PYTHONPATH=. and the build's PDK_ROOT."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import klayout.db as k

from flow.trim_macro_lef import TrimError, gaps, trim
from verif.layout.macro_supply import make_map

name = "RM_IHPSG13_1P_1024x32_c2_bm_bist"
sram = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram"
lef = sram / f"lef/{name}.lef"
gds = sram / f"gds/{name}.gds"
actual = make_map(str(lef), str(gds))
if actual != json.loads(Path(f"verif/layout/{name}.supply.json").read_text()):
    raise ValueError("Supply map does not match build inputs")
source = lef.read_text()
_, cuts = trim(source, actual)
columns = gaps(actual["pins"])
if len(columns) != 32 or len(cuts) != 32:
    raise ValueError("Expected 32 gaps and 32 removed pieces")

layout = k.Layout()
layout.read(str(gds))
top = layout.top_cell()
m4 = layout.layer(50, 0)
metal = k.Region(top.begin_shapes_rec(m4))


def box(rect):
    return k.DBox(*rect).to_itype(layout.dbu)


with TemporaryDirectory() as tmp:
    copy = str(Path(tmp) / "control.gds")
    for i, (gap, cut) in enumerate(zip(columns, sorted(cuts)), 1):
        common = box(gap) & box(cut)
        if common.empty() or common.area() <= 0:
            raise ValueError(f"Cut misses gap {i}")
        if not (metal & (k.Region(box(gap)) + k.Region(box(cut)))).is_empty():
            raise ValueError(f"Occupied gap {i}")
        # Exercise the complete GDS reader on one contaminated gap at a time.
        c = common.center()
        shape = top.shapes(m4).insert(k.Box(c.x-50, c.y-50, c.x+50, c.y+50))
        layout.write(copy)
        shape.delete()
        try:
            trim(source, make_map(str(lef), copy))
        except TrimError as e:
            if "has Metal4 metal" not in str(e):
                raise
        else:
            raise ValueError(f"Accepted metal at gap {i}")
        print(i, gap, cut, "empty, control rejected")
print(actual["lef_sha256"], actual["gds_sha256"])
