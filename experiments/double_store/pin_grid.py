# SPDX-License-Identifier: Apache-2.0
"""Explain DRT-0418 on the wide memory. This diagnostic cannot certify routing."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

import klayout.db as k

from waiver_controls import NAME
from verif.layout.macro_supply import placed_macros

sram = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram"
lef = sram / f"lef/{NAME}.lef"
gds = sram / f"gds/{NAME}.gds"
mapping = json.loads(Path(f"verif/layout/{NAME}.supply.json").read_bytes())
for file in (lef, gds):
    if sha256(file.read_bytes()).hexdigest() != mapping[file.suffix[1:] + "_sha256"]:
        raise ValueError(f"Wrong input {file}")

design = Path(sys.argv[1]).read_text()
warnings = Path(sys.argv[2]).read_text()
macros, unknown = placed_macros(design, [mapping])
(instance, _, (x0, y0), orient), = macros
if unknown or instance != "u_core.u_store.u_sram" or orient != "FS":
    raise ValueError("Unexpected memory placement")
dbu = int(re.search(r"UNITS DISTANCE MICRONS (\d+)", design)[1])
track = re.search(r"TRACKS X (\d+) DO (\d+) STEP (\d+) LAYER Metal2 ;", design)
start, count, pitch = map(int, track.groups())
tracks = range(start, start + count * pitch, pitch)
layout = k.Layout()
layout.read(str(gds))
top = layout.top_cell()
layer = layout.find_layer(10, 0)
if top.name != NAME or layer is None:
    raise ValueError("Unexpected GDS top or missing Metal2")
signals = set()
off = set()
for pin, body in re.findall(r"  PIN (\S+)\n(.*?)\n  END \1", lef.read_text(), re.S):
    if "USE SIGNAL" not in body:
        continue
    if pin in signals or re.findall(r"^      LAYER (\S+) ;", body, re.M) != ["Metal2"]:
        raise ValueError(pin)
    signals.add(pin)
    rect, = re.findall(r"RECT (.*?) ;", body)
    box = k.DBox(*map(float, rect.split()))
    local = box.to_itype(layout.dbu)
    metal = k.Region(top.begin_shapes_rec_overlapping(layer, local))
    if not (k.Region(local) - metal).is_empty():
        raise ValueError(f"Pin lacks Metal2 coverage: {pin}")
    # FS reflects Y only. Metal2 tracks run vertically.
    left = round((x0 + box.left) * dbu)
    right = round((x0 + box.right) * dbu)
    if not any(x in tracks for x in range(left, right + 1)):
        off.add(pin)

nets = Counter(re.findall(r"\( " + re.escape(instance) + r" (A_\S+) \)", design))
if len(signals) != 190 or nets != Counter(signals):
    raise ValueError("Each signal must appear exactly once in DEF connections")
reported = set(re.findall(r"\[DRT-0418\] Term " + re.escape(instance) +
                          r"/(\S+) has no pins on routing grid", warnings))
if not reported or reported != off:
    raise ValueError(f"Warning set differs by {sorted(reported ^ off)}")
print("DEF SHA-256", sha256(design.encode()).hexdigest())
print("Metal2 X tracks in DEF units", start, count, pitch, "units per micron", dbu)
print(len(signals), "pins covered by macro Metal2 and listed once in the DEF")
print(len(signals - off), "on a track,", len(off), "off track, exact warning set match")
for group, n in sorted(Counter(p.split("[")[0] for p in off).items()):
    print(group, n)
