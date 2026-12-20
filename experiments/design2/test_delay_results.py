"""Check the correspondence between the routed reports and the delayed pin runs."""
import json
from pathlib import Path
import unittest

import routed


LAB = Path(__file__).resolve().parent


def read(path):
    return json.loads((LAB / path).read_text())


class DelayResults(unittest.TestCase):
    def setUp(self):
        self.data = read("delays/results.json")
        self.runs = {(v["request"], v["corner"]): v for v in self.data["exchange"]}
        self.assertEqual(len(self.runs), len(self.data["exchange"]))

    def test_delays_belong_to_the_same_chip(self):
        self.assertEqual(self.data["source"], routed.SPEC["source"])
        self.assertEqual(self.data["staged_tree"], routed.SPEC["staged_tree"])
        self.assertEqual({n for n, _ in self.runs}, {40, 47, 48})
        self.assertEqual({k for _, k in self.runs}, {"fast", "slow"})
        for (request, corner), row in self.runs.items():
            layout = read(f"results/routed-{request}.json")
            self.assertEqual(row["nl_sha256"], layout["nl_sha256"])
            self.assertEqual(row["nl_sha256"], layout["corners"]["nl_sha256"])
            self.assertRegex(row["sdf_sha256"], "^[0-9a-f]{64}$")
            paths, ram = row["readback"], row["sram"]
            self.assertEqual(paths["corner"], corner)
            self.assertGreater(paths["paths_checked"], 90000)
            self.assertGreater(paths["wire_delays"], paths["zero_wire_delays"])
            self.assertEqual(paths["extra_paths"], 1)
            self.assertTrue(ram["test_clock_tied_low"] and ram["test_enable_tied_low"])
            self.assertEqual(ram["memory_output_bits"], 16)
            self.assertEqual(paths["ignored_check_blocks"] + paths["ignored_conditions"], ram["warnings"])

    def test_same_edges_and_transitions(self):
        rtl = self.data["rtl"]
        self.assertEqual(self.data["period_ps"], 20834)
        self.assertEqual(self.data["replay"], 178553)
        self.assertEqual(rtl["spi_samples"], 20280)
        self.assertEqual(rtl["sampled_edges"], 350840)
        signatures = set()
        for row in self.runs.values():
            timing = row["measurement"]
            for key in ("rises", "sampled_edges", "samples_sha256", "samples_and_host_sha256",
                        "spi_samples", "miso_unknown_changes", "output_changes"):
                self.assertEqual(timing[key], rtl[key])
            self.assertGreater(timing["min_miso_stable_ps"], 0)
            events = timing["events"]
            signatures.add(events["transitions_sha256"])
            self.assertEqual(events["changes"], rtl["output_changes"])
            self.assertEqual(events["same_bit_changed_twice"], 0)
            self.assertEqual(events["latest_ps"], timing["max_output_delay_ps"])
            self.assertLess(2 * events["latest_ps"], self.data["period_ps"])
        self.assertEqual(len(signatures), 1)

    def test_both_corners_used_the_same_67_recordings(self):
        cases = read("pin_replay/manifest.json")
        runs = self.data["intervals"]
        self.assertEqual(len(cases), 67)
        self.assertEqual({r["corner"] for r in runs}, {"fast", "slow"})
        self.assertEqual(len({r["measurement"]["vectors_sha256"] for r in runs}), 1)
        for run in runs:
            peer = self.runs[run["request"], run["corner"]]
            for key in ("nl_sha256", "sdf_sha256", "path_report_sha256", "readback", "sram"):
                self.assertEqual(run[key], peer[key])
            stats = run["measurement"]
            self.assertEqual(stats["episodes"], len(cases))
            for key in ("measured", "clocks"):
                self.assertEqual(stats[key], sum(t[key] for t in cases))


if __name__ == "__main__":
    unittest.main()
