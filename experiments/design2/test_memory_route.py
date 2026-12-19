"""A repaired route is useful evidence. It still needs a full build."""
import json
import unittest

from measure import KEYS
from prepare import HERE
from routed import RECORDS
from scorecard import blockers


class MemoryRoute(unittest.TestCase):
    def test_same_placement_and_per_bit_check(self):
        row = json.loads((HERE / "failed/mapped-preview-47.json").read_bytes())
        trial = RECORDS["memory-pin"]
        self.assertEqual((row["src"], row["staged_tree"]), (trial["source"], trial["staged_tree"]))
        self.assertEqual(row["before_repair_sha256"]["odb"], trial["input_odb_sha256"])
        self.assertEqual((row["request"], row["initial"]), (47, 47))
        start = row["probe_matches"]
        self.assertEqual(set(start), set(KEYS))
        self.assertEqual(start, trial["before_repair"])
        self.assertEqual(row["cells"] - start["cells"], row["added_buffers"])
        self.assertEqual((row["added_buffers"], row["delay_cells"], row["resized_cells"]), (12, 2, 12))
        self.assertEqual(row["area_um2"] - start["area_um2"], 218)
        self.assertEqual(row["wire_um"] - start["wire_um"], -11474)
        self.assertEqual(row["checks"]["supply_stripes"], 22)
        self.assertTrue(row["VPWR_connected"] and row["VGND_connected"])
        for key in ("slew", "cap", "fanout", "grid", "setup_fail", "hold_fail",
                    "drc", "antenna", "antenna_pins", "open"):
            self.assertEqual(row[key], 0)
        self.assertLess(start["setup_ns"], 0)
        self.assertGreaterEqual(row["setup_ns"], 0.5)
        self.assertGreaterEqual(row["hold_ns"], 0.15)
        self.assertEqual(row["scope"], "diagnostic_only")
        self.assertIn("complete GDS build", blockers(row))


if __name__ == "__main__":
    unittest.main()
