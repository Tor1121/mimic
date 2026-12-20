"""An extra hold margin counts only on the same routed chip as the physical checks."""
import json
from pathlib import Path
import unittest

from corners import CORNERS, verified
from scorecard import PIN_LIST
from reserve import stage

LAB = Path(__file__).resolve().parent
TRIALS = ("guard330-40", "guard330-47", "split-48")


class FinishedLayouts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = [json.loads((LAB / f"reserve/results/{key}.json").read_text()) for key in TRIALS]

    def test_same_frozen_chip_at_all_three_requests(self):
        self.assertEqual([(r["request"], r["initial"]) for r in self.rows], [(40, 46), (47, 47), (48, 48)])
        for field in ("def_sha256", "gds_sha256", "nl_sha256"):
            self.assertEqual(len({r[field] for r in self.rows}), 3)
        for row in self.rows:
            with self.subTest(request=row["request"]):
                self.assertEqual(row["selection"]["src"], stage.SRC)
                self.assertEqual(row["selection"]["base"], stage.MAIN)
                self.assertEqual(row["scope"], "gds")
                self.assertEqual(row["librelane_status"], 0)
                self.assertTrue(verified(row))
                for field, target in (("setup_ns", 0.50), ("hold_ns", 0.30)):
                    self.assertGreaterEqual(row[field], target)
                    self.assertEqual(row[field], min(row["corners"][c][field] for c in CORNERS))
                self.assertEqual(row["remaining_below_target"], 0)
                self.assertEqual(row["fanout"], 0)
                resumed = row["gds_resume"]
                self.assertEqual(resumed["stage"], "Magic.StreamOut")
                self.assertEqual(resumed["results_through_ir"], 0)
                files = resumed["restored_sha256"]
                self.assertEqual(len(files), 14)
                for key in ("def", "nl", "odb", "sdc"):
                    digests = [v for k, v in files.items() if k.startswith(key + "/")]
                    source = row["grid_recheck"] if key in ("odb", "sdc") else row
                    self.assertEqual(digests, [source[key + "_sha256"]])

    def test_original_pin_tests_and_physical_checks(self):
        for row in self.rows:
            with self.subTest(request=row["request"]):
                checks = row["checks"]
                self.assertEqual(checks["original_pin_list_sha256"], PIN_LIST)
                self.assertEqual(checks["routed_gate"], 58)
                self.assertEqual(checks["precheck"], 10)
                self.assertEqual(checks["latches"], 2931)
                self.assertEqual(checks["supply_stripes"], 22)
                self.assertTrue(checks["equivalent_zero"] and checks["equivalent_one"])
                self.assertTrue(checks["mutant_rejected"])
                self.assertEqual(row["magic__drc_error__count"], checks["magic_inside"])
                self.assertGreater(checks["magic_inside"], 0)
                self.assertEqual(checks["magic_outside"], 0)
                self.assertEqual(checks["overlap_entries"], 0)
                self.assertEqual(row["magic__illegal_overlap__count"], 0)
                self.assertEqual(row["design__lvs_error__count"], 0)

    def test_final_costs_on_the_page(self):
        chapter = (LAB.parents[1] / "docs/codex-experiment-2.md").read_text().split(
            "### Final cost on the frozen chip\n")[1].split("\n## ")[0]
        for row in self.rows:
            delta = row["change"]
            values = [f'{row["request"]}%', f'{row["setup_ns"]:+.6f}', f'{row["hold_ns"]:+.6f}',
                      f'{delta["setup_ns"]:+.6f}', f'{delta["area_um2"]:+,}', f'{delta["wire_um"]:+,}',
                      f'{row["checks"]["magic_inside"]:,}']
            self.assertEqual(chapter.count("| " + " | ".join(values) + " |"), 1)


if __name__ == "__main__":
    unittest.main()
