"""Distinguish an improved trial on saved wires from a complete build."""
from pathlib import Path
import json
import unittest

from measure import KEYS
from prepare import OPTIONS

FAILED = Path(__file__).resolve().parent / "failed"


def read(label):
    return json.loads((FAILED / (label + ".json")).read_bytes())


class ReceiverRoute(unittest.TestCase):
    def test_same_placement_and_hardware(self):
        original = read("rxfast-40")
        repaired = read("rxmargin-preview-40")
        spec = OPTIONS["rxfast"]
        for case, route in [(spec, original), (spec["timing"]["margin"], repaired)]:
            self.assertEqual(route["src"], spec["source"])
            self.assertEqual(route["staged_tree"], case["staged_tree"])
            self.assertEqual(route["request"], 40)
            self.assertEqual(route["initial"], 46)
            self.assertEqual(route["delay_cells"], 2)
            self.assertEqual(route["added_buffers"], 3)
            self.assertGreater(route["hold_ns"], 0)
            self.assertEqual(route["checks"]["supply_stripes"], 22)
            self.assertTrue(route["VGND_connected"] and route["VPWR_connected"])
            for name in ("drc", "grid", "slew", "cap", "fanout", "antenna",
                         "antenna_pins", "open", "hold_fail"):
                self.assertEqual(route[name], 0)
            for field in ("gds_sha256", "magic__drc_error__count", "design__lvs_error__count"):
                self.assertNotIn(field, route)

        self.assertEqual(original["scope"], "through_ir")
        self.assertEqual(original["stopped_at"], "Magic.DRC")
        self.assertLess(original["setup_ns"], 0)
        self.assertEqual(original["setup_fail"], 9)
        self.assertEqual(repaired["scope"], "diagnostic_only")
        self.assertEqual(repaired["source_pre_fill"], "ndrxfast40")
        self.assertEqual(set(repaired["probe_matches"]), set(KEYS))
        self.assertEqual(repaired["before_repair_sha256"], original["before_repair_sha256"])
        self.assertEqual(set(repaired["before_fill_sha256"]), {"def", "odb", "sdc", "nl", "pnl"})
        self.assertEqual(repaired["resized_cells"] - original["resized_cells"], 15)
        self.assertEqual(repaired["cells"], original["cells"])
        self.assertEqual(repaired["area_um2"] - original["area_um2"], 76)
        self.assertGreater(repaired["setup_ns"], 0)
        self.assertEqual(repaired["setup_fail"], 0)


if __name__ == "__main__":
    unittest.main()
