# SPDX-License-Identifier: Apache-2.0
"""In a copy of main: set the density and add the guide pass. Nothing else."""
import json
from pathlib import Path
import subprocess
import sys

density, lab, layers, fixed = int(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4] == "fixed"
here = Path(__file__).resolve().parent
sys.path.insert(0, str(lab))
from guides import stage
from release.prepare import ORIGIN, OVERLAY, PLUGIN, SCRIPT, get, plugin
from rc1.inputs import BASIS, STEPS, FIXED, UNSET, require

require(35 <= density <= 65, "Unsuitable density")
p = Path("src/config_merged.json")
text = p.read_text()
old = '"PL_TARGET_DENSITY_PCT": 40,'
require(text.count(old) == 1, "Expected main's original density")
new = text.replace(old, f'"PL_TARGET_DENSITY_PCT": {density},')
cfg = json.loads(new)
require(cfg == dict(json.loads(text), PL_TARGET_DENSITY_PCT=density), "Another setting changed")
require(cfg["meta"]["flow"] == "Classic" and cfg["meta"]["substituting_steps"] == STEPS, "Different steps")
require(all(cfg[k] == v for k, v in FIXED.items()), "Changed fixed setting")
require(not any(k in cfg for k in UNSET), "Unexpected setting")
if fixed:
    # Leave one place on each clock leaf for an antenna diode. The library
    # allows eight loads.
    cfg.update(CTS_SINK_CLUSTERING_SIZE=7)
    new = json.dumps(cfg, indent=2) + "\n"
if layers == "metal1":
    # Fill comes after routing, and decap cells have Metal1 between their rails.
    cfg.update(RT_MIN_LAYER="Metal1", RT_CLOCK_MIN_LAYER="Metal2", DECAP_CELLS=[])
    new = json.dumps(cfg, indent=2) + "\n"
else:
    require(layers == "original", "Unknown layer choice")
p.write_text(new)

base = get(BASIS, PLUGIN)
require(Path(PLUGIN).read_bytes() == base and not Path(SCRIPT).exists(), "Unexpected initial plugin")
original = Path("../evidence/original-obstacle.py").resolve()
original.write_bytes(get(ORIGIN, SCRIPT))
overlay = Path("../evidence/guide-overlay").resolve()
require(stage.stage(original, overlay)["overlay"] == OVERLAY, "Different guide pass")
guide = (overlay / "obstacle.py").read_text()
if layers == "metal1":
    # The pass writes a changed net's guides again and must know every layer.
    known = 'for i in (2, 3, 4)}'
    require(guide.count(known) == 1, "Expected one list of layers")
    guide = guide.replace(known, 'for i in (1, 2, 3, 4)}')
    # Metal1 runs sideways like Metal3. Where a wire on it crossed the memory's
    # right edge, keep the outside part and climb to the same Metal4 bend.
    for a, b in (
            ('if g.low < 2 or g.high > 4:', 'if g.low < 1 or g.high > 4:'),
            ('if g.low != 3 or g.high != 3 or g.Y != g.y + pitch:',
             'if g.low not in (1, 3) or g.high != g.low or g.Y != g.y + pitch:'),
            ("        via(3, x, g.y)\n",
             "        for layer in range(g.low, 4):\n            via(layer, x, g.y)\n")):
        require(guide.count(a) == 1, "Expected one " + a.strip())
        guide = guide.replace(a, b)
Path(SCRIPT).write_text(guide)
text = plugin(base, get(ORIGIN, PLUGIN)).decode()
if fixed:
    # What repair.patch does is written in its comments and tests. Here: keep the
    # measured route, and with MIMIC_SECOND repair a finished one once more.
    for a, b in (
            ("        with TemporaryDirectory(dir=output) as scratch:\n            build = Path(scratch)\n"
             '            probe_in = self.guided(state_in, "guides-probe")\n'
             "            routed = self.probe(probe_in, build)\n",
             '        second = os.environ.get("MIMIC_SECOND")\n        if second:\n'
             "            build, routed = Path(second), state_in\n"
             "        else:\n"
             '            build = output / "probe"\n            build.mkdir()\n'
             '            routed = self.probe(self.guided(state_in, "guides-probe"), build)\n'
             "        if True:\n"),
            ("from tempfile import TemporaryDirectory\n", "import os\n")):
        require(text.count(a) == 1, "Expected the released repair step")
        text = text.replace(a, b)
    subprocess.run(["patch", "-p1", "--fuzz=0", "-i", str(here / "repair.patch")], check=True)
Path(PLUGIN).write_text(text)
print(f"Main's settings, density {density}, guide pass before both detailed routes, layers: {layers}")
