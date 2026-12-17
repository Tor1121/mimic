"""Keep the Tiny Tapeout clock and the physical target consistent."""

import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]


class SubmissionTarget(unittest.TestCase):
    def test_clock_and_placement(self):
        info = (ROOT / "info.yaml").read_text()
        clocks = re.findall(r"^  clock_hz:\s*(\d+)\s*$", info, re.M)
        self.assertEqual(clocks, ["48000000"])
        cfg = json.loads((ROOT / "src/config.json").read_text())
        self.assertAlmostEqual(cfg["CLOCK_PERIOD"], 1e9 / int(clocks[0]), places=6)
        self.assertEqual(cfg["PL_TARGET_DENSITY_PCT"], 40)
        self.assertTrue(cfg["PL_TIMING_DRIVEN"])
        self.assertEqual(cfg["OPENROAD_THREADS"], 5)
        self.assertEqual(cfg["DRT_OPT_ITERS"], 60)
        self.assertEqual(cfg["meta"]["substituting_steps"]["-OpenROAD.DetailedRouting"],
                         "Project.RepairRouting")
