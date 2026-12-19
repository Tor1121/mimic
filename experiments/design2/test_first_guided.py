"""An empty short report only counts with a completed route and an antenna check."""
import hashlib
import json
import unittest

from first_route import first_route
from guided import SPEC
from prepare import HERE
from test_first_route import LOG


class FirstGuided(unittest.TestCase):
    def test_zero_markers_still_need_the_last_round_and_antenna_counters(self):
        leading, _, rest = LOG.replace("= 3.", "= 0.").partition("Viol/Layer")
        done = leading + "[INFO DRT-0267]" + rest.split("[INFO DRT-0267]", 1)[1]
        count = first_route(done + LOG)
        self.assertEqual(count["violations_by_iteration"], [0])
        self.assertEqual(count["final_violations"], {})
        self.assertEqual(count["antenna_pins"], 2)
        with self.assertRaises(ValueError):
            first_route(leading)
        with self.assertRaises(ValueError):
            first_route(done.replace("0th", "1st"))

    def test_the_guide_change_keeps_the_placement(self):
        old = json.loads((HERE / "failed/combined-pre-antenna-40.json").read_text())
        new = json.loads((HERE / "combined/first-40.json").read_text())
        self.assertEqual(new["src"], SPEC["source"])
        self.assertEqual(new["staged_tree"], SPEC["staged_tree"])
        self.assertEqual(new["scope"], old["scope"])
        self.assertEqual(new["request"], old["request"])
        self.assertFalse({"setup_ns", "hold_ns", "gds_sha256"} & new.keys())
        same = new["same_inputs_sha256"]
        self.assertEqual(set(same), {"odb", "def", "sdc", "nl", "pnl"})
        self.assertEqual(same["odb"], old["placement_odb_sha256"])
        self.assertNotEqual(new["pre_antenna_odb_sha256"], old["pre_antenna_odb_sha256"])
        probe, = [r for r in SPEC["probes"] if r["request"] == new["request"]]
        self.assertEqual(probe["placement_odb_sha256"], same["odb"])
        self.assertEqual(new["guide_step"], {k: probe[k] for k in ("affected_nets", "removed", "added")})
        before, after = old["first_route"], new["first_route"]
        counts = after["violations_by_iteration"]
        self.assertEqual(len(counts), 19)
        self.assertEqual((before["violations_by_iteration"][-1], counts[-1]), (43, 0))
        self.assertEqual(after["final_violations"], {})
        self.assertEqual(new["report_sha256"], hashlib.sha256(b"").hexdigest())
        self.assertEqual(after["wire_um"] - before["wire_um"], 504)
        self.assertEqual(before["vias"] - after["vias"], 147)
        self.assertEqual(after["antenna_nets"], after["antenna_pins"])
        self.assertEqual(before["antenna_pins"] - after["antenna_pins"], 9)


if __name__ == "__main__":
    unittest.main()
