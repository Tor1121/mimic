"""A route can alternate between ordinary passes and work on stubborn areas."""
import json
import unittest

from combine import SPEC
from guided import SPEC as GUIDES
from prepare import HERE

from first_route import first_route
from test_first_route import LOG


class Iterations(unittest.TestCase):
    def test_accept_the_two_tile_passes_and_require_every_round(self):
        rounds = """[INFO DRT-0195] Start 0th optimization iteration.
[INFO DRT-0199] Number of violations = 15.
[INFO DRT-0195] Start 1st guides tiles iteration.
[INFO DRT-0199] Number of violations = 5.
[INFO DRT-0195] Start 2nd stubborn tiles iteration."""
        text = LOG.replace("[INFO DRT-0195] Start 0th optimization iteration.", rounds)
        self.assertEqual(first_route(text)["violations_by_iteration"], [15, 5, 3])
        for wrong in ("1st unknown", "2nd guides tiles", "3rd guides tiles"):
            with self.assertRaisesRegex(ValueError, "Missing iteration"):
                first_route(text.replace("1st guides tiles", wrong))

    def test_combined_first_route(self):
        row = json.loads((HERE / "failed/combined-pre-antenna-40.json").read_text())
        self.assertEqual(row["scope"], "before_antenna_repair")
        self.assertFalse({"hold_ns", "setup_ns", "gds_sha256"} & row.keys())
        for key in ("src", "staged_tree"):
            self.assertEqual(row[key], SPEC["source" if key == "src" else key])
        guides, = [s for s in GUIDES["probes"] if s["request"] == row["request"]]
        self.assertEqual(guides["placement_odb_sha256"], row["placement_odb_sha256"])
        self.assertEqual(guides["affected_nets"], row["deep_guide_nets"])
        self.assertLessEqual(row["nets_with_shorts"], row["deep_guide_nets"])
        before = row["first_route"]
        rounds = before["violations_by_iteration"]
        self.assertEqual(len(rounds), 61)
        self.assertEqual((rounds[0], rounds[36], rounds[-1]), (52456, 175, 43))
        counts = before["final_violations"]
        self.assertEqual(sum(counts["Short"].values()), row["shorts_on_those_nets"])
        self.assertEqual(sum(counts["Metal Spacing"].values()), row["other_errors_outside_memory"])
        self.assertEqual(sum(sum(t.values()) for t in counts.values()), rounds[-1])
        self.assertEqual(row["nets_with_shorts"], 3)
        self.assertEqual(row["shorts_inside_memory"], 37)
        self.assertLessEqual(abs(before["wire_um"] - sum(before["by_layer_um"].values())), 1)
        self.assertEqual(before["antenna_nets"], before["antenna_pins"])


if __name__ == "__main__":
    unittest.main()
