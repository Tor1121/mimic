"""Separate the CRC probe, its antenna repairs and the actual routed layout."""
import json
import unittest

from corners import verified
from prepare import HERE
from reserve.decision import COST, timing


def read(name):
    return json.loads((HERE / (name + ".json")).read_bytes())


class CrcRetry(unittest.TestCase):
    def setUp(self):
        self.first = read("timing/wires-crcroute-40")
        self.row = read("timing/crcroute-40")
        self.page = (HERE.parents[1] / "docs/codex-experiment-2.md").read_text().splitlines()

    def test_same_ten_inputs_as_the_interrupted_attempt(self):
        r = self.row
        original = read("failed/crcroute-interrupted-40")
        guides = read("timing/first_guides")["crcroute"]
        trial = read("timing/individual")["crcroute"]
        self.assertEqual(r["staged_tree"], trial["staged_tree"])
        for item in (self.first, r["route_restart"], guides):
            self.assertEqual(item["src"], r["src"])
        self.assertEqual(r["src"], trial["source"])
        self.assertEqual(r["src"], original["source"])
        self.assertEqual(r["clock_ns"], original["clock_ns"])
        self.assertEqual(r["route_restart"]["inputs_sha256"], original["inputs_sha256"])
        self.assertEqual(len(original["inputs_sha256"]), 10)
        self.assertEqual(r["before_repair_sha256"], self.first["before_repair_sha256"])
        self.assertEqual(r["before_repair_sha256"]["odb"], guides["before"])
        self.assertEqual(r["before_repair_sha256"]["def"], guides["after_def_sha256"])
        edits = r["guide_edits"]
        self.assertEqual(guides["changes"], dict(nets=edits["affected_nets"], boxes=edits["removed"],
                                                 new=edits["added"], links=edits["short_links"]))

    def test_three_routes_with_their_own_distances_and_failures(self):
        routes = (self.first["first_route"], self.row["after_diodes"], self.row["final_route"])
        self.assertEqual(self.first["diodes_inserted_after"], 21)
        self.assertEqual([r["antenna_nets"] for r in routes], [21, 0, 0])
        for i, r in enumerate(routes):
            series = r["violations_by_iteration"]
            slots = r["measured_iterations"] + r["skipped_iterations"]
            self.assertEqual(sorted(slots), list(range(len(slots))))
            self.assertEqual(len(series), len(r["measured_iterations"]))
            self.assertEqual(series[-1], [4, 6, 0][i])
            self.assertEqual(series[-1], sum(sum(x.values()) for x in r["final_violations"].values()))
            self.assertLessEqual(abs(sum(r["by_layer_um"].values()) - r["wire_um"]), 5)
            row = (f"| {i + 1} | {len(series)} | {len(r['skipped_iterations'])} | {series[-1]} | "
                   f"{r['antenna_nets']} | {r['wire_um']:,} | {r['vias']:,} |")
            self.assertEqual(self.page.count(row), 1)
        self.assertEqual(routes[-1]["wire_um"], self.row["wire_um"])
        self.assertEqual(self.row["drc"], 0)
        self.assertEqual(self.row["antenna"], 0)

    def test_clean_sta_still_misses_the_hold_target(self):
        r = self.row
        self.assertEqual((r["scope"], r["librelane_status"]), ("through_ir", 0))
        self.assertTrue(verified(r))
        self.assertEqual(r["overlap"]["nl_sha256"], r["nl_sha256"])
        self.assertEqual(r["overlap"]["below_target"], 379)
        self.assertLess(r["probe"]["setup_ns"], 0)
        self.assertGreater(r["setup_ns"], .5)
        self.assertFalse(timing(r["setup_ns"], r["hold_ns"]))
        ref = read("results/base-40")
        self.assertEqual(r["change"], {k: r[k] - ref[k] for k in COST})
        self.assertEqual((r["grid"], r["checks"]["supply_stripes"]), (0, 22))
        self.assertTrue(r["VPWR_connected"] and r["VGND_connected"])
        row = (f"| {r['request']}% | {r['initial']:g}% | {r['cells']:,} | {r['area_um2']:,} | "
               f"{r['wire_um']:,} | {r['setup_ns']:+.6f} | {r['hold_ns']:+.6f} | "
               f"{r['VPWR_mV']:.6f} | {r['VGND_mV']:.6f} |")
        self.assertEqual(self.page.count(row), 1)


if __name__ == "__main__":
    unittest.main()
