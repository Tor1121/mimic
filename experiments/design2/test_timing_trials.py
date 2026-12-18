"""Diagnostic repairs must refer to the actual input route and the chosen patch."""
import json
from pathlib import Path
import unittest

from prepare import TRIALS


HERE = Path(__file__).resolve().parent


class Reroutes(unittest.TestCase):
    def test_short_crc_paths(self):
        self.check_crc("pins", 40)

    def check_crc(self, patch, request):
        first = json.loads((HERE / f"results/crc-{request}.json").read_text())
        trial = json.loads((HERE / f"failed/crc-{patch}-{request}.json").read_text())
        self.assertEqual(trial["scope"], "diagnostic_only")
        self.assertNotIn("gds_sha256", trial)
        self.assertEqual(trial["src"], TRIALS["crc"]["timing"][patch]["source"])
        before = first["diagnostic"]
        for key in ("request", "initial", "least_congested", "macro_um2"):
            self.assertEqual(trial[key], first[key])
        self.assertEqual(trial["source_pre_fill"], before["source_of_pre_fill_route"])
        self.assertEqual(trial["before_fill_sha256"], before["before_fill_sha256"])
        self.assertEqual(trial["matching_measurements"], len(before["trial_values"]))
        self.assertEqual(trial["verified_cells"], first["cells"] + 1)
        self.assertNotEqual(trial["nl_sha256"], first["nl_sha256"])
        self.assertNotEqual(trial["def_sha256"], first["def_sha256"])
        self.assertTrue(trial["VPWR_connected"] and trial["VGND_connected"])
        for limit in ("setup", "hold"):
            self.assertEqual(trial[limit + "_ns"] < 0, trial[limit + "_fail"] > 0)
