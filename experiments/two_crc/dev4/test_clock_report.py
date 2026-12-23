# SPDX-License-Identifier: Apache-2.0
"""Clock evidence must survive archive restoration and hold rerouting."""
from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest

from clock_report import CORNERS, ITERS, NDR, report


class ClockReport(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run = Path(tmp.name)
        self.merged = {"PL_TARGET_DENSITY_PCT": 51, NDR: "none"}
        self.metrics = {key+"__corner:"+corner: value for corner in CORNERS for key, value in (
            ("timing__setup__ws", 0.7), ("timing__hold__ws", 0.2),
            ("clock__skew__worst_setup", 0.4), ("clock__skew__worst_hold", -0.5))}
        self.save("59-openroad-stapostpnr/state_out.json", {"metrics": self.metrics})
        self.save("final/metrics.json", self.metrics)
        self.route("none", 50)

    def save(self, path, value):
        dest = self.run/path
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(json.dumps(value))

    def route(self, rule, iters):
        self.save("resolved.json", {**self.merged, NDR: rule, ITERS: iters})
        self.save("37-openroad-cts/config.json", {NDR: rule})
        self.save("41-openroad-globalrouting/config.json", {ITERS: iters})

    def test_signed_skew_and_hold_provenance(self):
        ordinary = report(self.run, self.merged)
        self.assertEqual(ordinary["corners"][CORNERS[0]]["hold_skew_ns"], -0.5)
        base = {"clock_report": ordinary}
        self.assertTrue(report(self.run, self.merged, base)["inherited"])
        self.merged.pop(NDR)
        self.merged[ITERS] = 5
        self.route("half", 5)
        self.assertEqual(report(self.run, self.merged)["settings"][ITERS], 5)
        with self.assertRaises(ValueError):
            report(self.run, self.merged, base)

    def test_reject_wrong_step_and_unintended_default(self):
        self.save("37-openroad-cts/config.json", {NDR: "half"})
        with self.assertRaises(ValueError):
            report(self.run, self.merged)
        self.merged.pop(NDR)
        self.route("half", 50)
        with self.assertRaises(ValueError):
            report(self.run, self.merged)
        self.merged["PL_TARGET_DENSITY_PCT"] = 50
        self.route("half", 50)
        self.assertEqual(report(self.run, self.merged)["settings"][NDR], "half")

    def test_final_must_match_extraction(self):
        for key in self.metrics:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.save("final/metrics.json", {**self.metrics, key: 1.5})
                report(self.run, self.merged)


if __name__ == "__main__":
    unittest.main()
