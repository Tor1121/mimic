# SPDX-License-Identifier: Apache-2.0
"""Exercise the paired intermediate results on the two recorded routes."""
from gzip import decompress
import json
import unittest

import pair


class Actual(unittest.TestCase):
    def setUp(self):
        self.reports = json.loads(pair.PAIR.read_bytes())
        self.raw = json.loads(decompress(pair.RAW.read_bytes()))

    def test_control(self):
        results = pair.compare(self.reports, self.raw)
        self.assertEqual(results["sequential"], 1)
        self.assertEqual(results["trial_area_um2"], 298)
        self.assertAlmostEqual(results["setup_ns"], -1.019650, places=6)
        self.assertAlmostEqual(results["hold_ns"], .047802, places=6)
        self.assertEqual(results["setup_violations"], 31)

    def test_wrong_stage(self):
        del self.raw["fair"][pair.b.EARLY[-1]]
        with self.assertRaisesRegex(ValueError, "Wrong steps"):
            pair.compare(self.reports, self.raw)

    def test_source(self):
        self.reports["candidate_A"]["src"] = self.reports["fair"]["src"]
        with self.assertRaisesRegex(ValueError, "Source"):
            pair.compare(self.reports, self.raw)

    def test_stale_timing(self):
        k = pair.b.EARLY[-1]
        self.raw["fair"][k] = self.raw["candidate_A"][k]
        with self.assertRaisesRegex(ValueError, "Different reports"):
            pair.compare(self.reports, self.raw)

    def test_kit(self):
        config = self.raw["candidate_A"]
        config["resolved.json"] = config["resolved.json"].replace(pair.KIT, "89d42ee6")
        with self.assertRaisesRegex(ValueError, "historical kit"):
            pair.compare(self.reports, self.raw)

    def test_resolved(self):
        config = self.raw["fair"]
        settings = json.loads(config["resolved.json"])
        settings["CLOCK_PERIOD"] = 25
        config["resolved.json"] = json.dumps(settings)
        with self.assertRaisesRegex(ValueError, "Different settings"):
            pair.compare(self.reports, self.raw)

    def test_endpoints(self):
        self.reports["candidate_A"]["measurements"]["setup_violations"] = 0
        with self.assertRaisesRegex(ValueError, "Wrong measurements"):
            pair.compare(self.reports, self.raw)

    def test_arithmetic(self):
        self.reports["fair_minus_candidate_A"]["setup_ns"] *= -1
        with self.assertRaisesRegex(ValueError, "Wrong difference"):
            pair.compare(self.reports, self.raw)


if __name__ == "__main__":
    unittest.main()
