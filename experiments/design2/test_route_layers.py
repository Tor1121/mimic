"""An empty Metal4 column is useful only if the other columns explain every error."""
import json
import unittest

from prepare import HERE
from route_layers import measure

FIRST = """+ detailed_route -droute_end_iter 60 -or_seed 42 -verbose 1
[INFO DRT-0267] setup
[INFO DRT-0195] Start 0th optimization iteration.
Completing 90% with 8 violations.
[INFO DRT-0199] Number of violations = 6.
Viol/Layer Metal2 Via2 Metal4
Metal Spacing 1 0 1
Short 1 1 2
[INFO DRT-0267] time
[INFO DRT-0195] Start 1st optimization iteration.
[INFO DRT-0199] Number of violations = 1.
Viol/Layer Metal2
Metal Spacing 1
[INFO DRT-0267] time
"""


class Layers(unittest.TestCase):
    def test_use_the_table_in_each_round_of_the_first_route(self):
        self.assertEqual(measure(FIRST + FIRST, 1), [[6, 2, 3, 2], [1, 1, 0, 0]])
        # A later route with the missing round cannot complete the first one.
        cut = FIRST.rsplit("[INFO DRT-0267]", 1)[0]
        with self.assertRaises(ValueError):
            measure(cut + FIRST, 1)

    def test_reject_missing_or_miscounted_checks(self):
        for old, new in [("1st", "2nd"), ("seed 42", "seed 41"), ("= 6.", "= 5."),
                         ("Metal4", "Metal2"), ("1 1 2", "1 3"), ("1 1 2", "1 4 -1"),
                         ("Short", "Metal Spacing"), ("Viol/Layer", "Missing")]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                measure(FIRST.replace(old, new), 1)

    def test_same_placement_before_and_after_rerouting_the_larger_store(self):
        def read(name):
            return json.loads((HERE / (name + ".json")).read_bytes())
        stats = read("timing/store-layers")
        inputs = read("failed/store-placement")
        guide = read("timing/first_guides")["storeroute"]
        self.assertEqual(stats["trial"], "store")
        self.assertEqual(stats["changed"], guide["changes"])
        self.assertEqual(stats["placement_sha256"], inputs["before_repair_sha256"]["odb"])
        self.assertEqual(guide["before"], stats["placement_sha256"])
        self.assertEqual(guide["after_def_sha256"], inputs["before_repair_sha256"]["def"])
        self.assertEqual(stats["columns"], ["all", "Metal2", "Metal4", "shorts_Metal4"])
        self.assertEqual([t[0] for t in stats["before"]],
                         inputs["before_antenna_repair"]["violations_by_iteration"][:16])
        for key in ["before", "after"]:
            self.assertEqual(len(stats[key]), 16)
            for total, second, fourth, shorts in stats[key]:
                self.assertGreaterEqual(total, second + fourth)
                self.assertGreaterEqual(fourth, shorts)
        self.assertEqual(stats["before"][13], [2451, 12, 2438, 2424])
        self.assertEqual(stats["after"][13], [36, 36, 0, 0])
        self.assertEqual(stats["after"][15], [11, 11, 0, 0])


if __name__ == "__main__":
    unittest.main()
