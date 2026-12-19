"""Verify the queue reroute against the same placement before moving one inverter."""
import json
from pathlib import Path
import unittest

from prepare import OPTIONS

FAILED = Path(__file__).resolve().parent / "failed"


class InverterTrip(unittest.TestCase):
    def test_fix_and_reserves_on_the_same_input(self):
        old, new = [json.loads((FAILED / f"queue{tag}-preview-40.json").read_text())
                    for tag in ("margin", "bend")]
        for trial, row in (("margin", old), ("bend", new)):
            spec = OPTIONS["queue"]["timing"][trial]
            self.assertEqual((row["src"], row["staged_tree"]), (spec["source"], spec["staged_tree"]))
            self.assertEqual(row["scope"], "diagnostic_only")
            self.assertEqual((row["request"], row["initial"]), (40, 46))
            self.assertEqual(row["checks"]["supply_stripes"], 22)
            self.assertTrue(row["VPWR_connected"] and row["VGND_connected"])
            for field in ("grid", "antenna", "antenna_pins", "open", "drc",
                          "hold_fail", "slew", "fanout", "cap"):
                self.assertEqual(row[field], 0)
        for key in ("before_fill_sha256", "before_repair_sha256", "probe_matches",
                    "verified_cells", "resized_cells", "added_buffers", "delay_cells",
                    "cells", "area_um2", "macro_um2"):
            self.assertEqual(old[key], new[key], key)
        self.assertEqual((old["setup_fail"], new["setup_fail"]), (1, 0))
        self.assertGreater(new["setup_ns"] - old["setup_ns"], 0.5)
        self.assertEqual(old["wire_um"] - new["wire_um"], 460)
        self.assertTrue(0 < new["setup_ns"] < 0.5)
        self.assertTrue(0 < new["hold_ns"] < 0.15)


if __name__ == "__main__":
    unittest.main()
