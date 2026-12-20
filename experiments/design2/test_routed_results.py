"""The acceptance figures come from one design at all three placements."""
import json
import unittest

from corners import CORNERS
import guided
from prepare import HERE
import routed
from scorecard import blockers, check_identity, costs, margins


def read(name):
    return json.loads((HERE / (name + ".json")).read_bytes())


class RoutedResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = read("combined/guide-results")
        cls.rows = [read(f"results/routed-{q}") for q in (40, 47, 48)]

    def test_same_source_and_three_placements(self):
        self.assertEqual([(r["request"], r["initial"]) for r in self.rows], [(40, 46), (47, 47), (48, 48)])
        self.assertEqual(len({r["before_repair_sha256"]["odb"] for r in self.rows}), 3)
        self.assertEqual(len({r["nl_sha256"] for r in self.rows}), 3)
        files = sorted(item.split("\t")[1] for step in routed.STEPS.values() for item in step)
        for row, earlier, guides in zip(self.rows, self.previous, routed.SPEC["probes"], strict=True):
            q = row["request"]
            with self.subTest(request=q):
                check_identity(row, "routed", q)
                check_identity(earlier, "guided", q)
                self.assertEqual(row["before_repair_sha256"], earlier["before_repair_sha256"])
                self.assertEqual(row["before_repair_sha256"]["odb"], guides["placement_odb_sha256"])
                self.assertEqual(guides["request"], q)
                restart = row["route_restart"]
                self.assertEqual(restart["stage"], "Project.RepairRouting")
                self.assertEqual(restart["src"], routed.SPEC["source"])
                self.assertEqual(restart["placement_src"], guided.SPEC["source"])
                self.assertTrue(restart["unchanged_config"])
                self.assertEqual(restart["changed_files"], files)
                values = restart["inputs_sha256"]
                self.assertEqual(len(values), 10)
                self.assertTrue(set(row["before_repair_sha256"].values()) <= set(values.values()))
                self.assertEqual(values["<top>.odb"], row["before_repair_sha256"]["odb"])
                self.assertEqual(row["guide_edits"], {key: guides[key] for key in
                                 ("affected_nets", "removed", "added", "short_links")})

    def test_complete_sweep(self):
        for row in self.rows:
            q = row["request"]
            with self.subTest(request=q):
                self.assertEqual(blockers(row), [])
                for field in ("setup_ns", "hold_ns"):
                    self.assertEqual(row[field], min(row["corners"][k][field] for k in CORNERS))
                self.assertEqual(row["nl_sha256"], row["routed_netlist_at_ir_sha256"])
                self.assertEqual(costs(row, read(f"results/base-{q}"))["macro_um2"], 0)
                diodes = row["antenna_cells"]
                self.assertEqual(row["repairs"]["nets"] + diodes["final"] - diodes["first"],
                                 row["cells"] - row["probe"]["cells"])
                self.assertLess(row["probe"]["setup_ns"], 0)
                for mode, key in (("min", "hold_ns"), ("max", "setup_ns")):
                    first = row["before_repair_path_report"][mode]["first"]
                    self.assertAlmostEqual(first["slack"], row["probe"][key], delta=0.000002)
        setup, hold = margins(self.rows)
        self.assertGreaterEqual(setup, 0.50)
        self.assertGreaterEqual(hold, 0.15)
        page = (HERE.parents[1] / "docs/codex-experiment-2.md").read_text()
        self.assertIn(f"+{setup:.6f} ns setup", page)
        self.assertIn(f"+{hold:.6f} ns hold", page)


if __name__ == "__main__":
    unittest.main()
