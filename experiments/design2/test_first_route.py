"""A pre-antenna measurement cannot establish timing or a clean route."""
import json
from unittest import TestCase

from first_route import first_route
from prepare import HERE, TRIALS


LOG = """+ detailed_route -droute_end_iter 60
[INFO DRT-0195] Start 0th optimization iteration.
[INFO DRT-0199] Number of violations = 3.
Viol/Layer       Metal2 Metal4
Metal Spacing         0      1
Short                 1      1
[INFO DRT-0267] cpu time
Total wire length = 123 um.
Total wire length on LAYER Metal2 = 54 um.
Total wire length on LAYER Metal4 = 68 um.
Total number of vias = 5.
+ check_antennas
[INFO ANT-0002] Found 1 net violations.
[INFO ANT-0001] Found 2 pin violations.
"""


class FirstRoute(TestCase):
    def test_keep_measurements_together(self):
        record = first_route(LOG + LOG.replace("123 um", "456 um"))
        self.assertEqual(record["wire_um"], 123)
        self.assertEqual(record["final_violations"]["Short"]["Metal2"], 1)
        self.assertEqual(record["antenna_pins"], 2)
        for old, new in (("3.", "4."), ("123 um", "456 um"), ("0th", "4th"),
                         ("+ check_antennas", "stopped"), ("pin violations", "missing")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                first_route(LOG.replace(old, new))

    def test_wider_macro_failed_after_first_route(self):
        trial = json.loads((HERE / "failed/store-placement.json").read_text())
        self.assertEqual(trial["src"], TRIALS["store"]["source"])
        self.assertEqual(trial["scope"], "global_route_only")
        self.assertEqual(trial["requests"], [40, 47, 48])
        self.assertGreater(trial["initial"], max(trial["requests"]))
        self.assertNotEqual(trial["exit_code_40"], 0)
        self.assertTrue(all(trial["grid_connected"].values()))
        self.assertEqual(trial["grid"], 0)
        self.assertFalse({"setup_ns", "hold_ns", "wire_um", "gds_sha256"} & trial.keys())
        before = trial["before_antenna_repair"]
        counts = before["violations_by_iteration"]
        self.assertEqual(len(counts), 61)
        self.assertEqual((counts[0], counts[-1]), (59992, 2233))
        rows = before["final_violations"]
        self.assertEqual(sum(sum(row.values()) for row in rows.values()), counts[-1])
        self.assertEqual(rows["Short"]["Metal4"], 2081)
        self.assertEqual(before["wire_um"], 3099909)
        self.assertLessEqual(abs(before["wire_um"] - sum(before["by_layer_um"].values())), 1)
        self.assertEqual(before["antenna_nets"], before["antenna_pins"])
        self.assertEqual(before["antenna_nets"], 17)
