"""Tie each saved-verdict run to one netlist, one timing file and all its reset sinks."""
import json
from pathlib import Path
import unittest

LAB = Path(__file__).resolve().parent


def read(relative):
    return json.loads((LAB / relative).read_bytes())


class TimedResults(unittest.TestCase):
    def setUp(self):
        self.runs = read("startup/timed-receipts.json")
        self.sinks = {r["layout"]: r for r in read("startup/reset-arrivals.json")}

    def test_fresh_readback_at_each_corner(self):
        original = {(r["nl_sha256"], r["corner"]): r for r in read("delays/results.json")["exchange"]}
        layouts = {v["layout"] for v in self.runs}
        self.assertIn("results/routed-48.json", layouts)
        self.assertEqual(len({v["commands_sha256"] for v in self.runs}), 1)
        for layout in layouts:
            runs = [v for v in self.runs if v["layout"] == layout]
            self.assertCountEqual([v["timing"]["corner"] for v in runs], ["fast", "slow"])
            for result in runs:
                audit, ram = result["timing"], result["macro"]
                mode = audit["corner"]
                paths = self.sinks[layout][mode]
                self.assertEqual(result["nl_sha256"], read(layout)["nl_sha256"])
                for name in ("nl_sha256", "sdf_sha256"):
                    self.assertEqual(result[name], paths[name])
                self.assertEqual(result["state"], paths["registers"])
                if layout.startswith("results/"):
                    previous = original[result["nl_sha256"], mode]
                    self.assertEqual(audit, previous["readback"])
                    self.assertEqual(ram, previous["sram"])
                    if read(layout)["request"] == 48:
                        sample = result["reset"]
                        self.assertEqual(sample["early_bits"], paths["late_rounded"][:12])
                        self.assertEqual(sample["late"], len(paths["late_rounded"]))
                        self.assertEqual(paths["last_rounded_ps"] - sample["reset_ps"],
                                         4 if mode == "slow" else 2)
                self.assertEqual(ram["memory_output_bits"], 16)
                self.assertTrue(ram["test_clock_tied_low"] and ram["test_enable_tied_low"])
                self.assertGreater(audit["wire_delays"], audit["zero_wire_delays"])
                self.assertGreater(audit["paths_checked"], 0)
                self.assertEqual(audit["extra_paths"], 1)
                self.assertEqual(audit["ignored_conditions"] + audit["ignored_check_blocks"], ram["warnings"])

    def test_time_of_last_unknown_is_measured(self):
        page = (LAB.parents[1] / "docs/codex-experiment-2.md").read_text().splitlines()
        for v in self.runs:
            sample = v["reset"]
            self.assertEqual((v["samples"], v["rises"], v["replies"]), (8920, 99822, 104))
            next_edge = 100000 + 20834 * v["rises"] + 10417
            self.assertEqual(v["control_ps"], [next_edge + 100, next_edge + 300])
            self.assertLess(max(sample["state_ps"], sample["reset_ps"], sample["pins_ps"]), 110417)
            self.assertEqual(sample["initial_pins"], sample["armed_pins"])
            self.assertRegex(sample["armed_pins"], "^[01]{8} [01]{8} [01]{8}$")
            self.assertEqual(sample["late"], sample["unknown"])
            self.assertEqual(len(sample["early_bits"]), min(12, sample["unknown"]))
            audit = v["timing"]
            mode = audit["corner"]
            if mode == "fast":
                self.assertEqual(sample["unknown"], 0)
            q = read(v["layout"])["request"]
            label = "Original" if v["layout"].startswith("results/") else "Extra hold"
            row = (f"| {label} | {q}% | {mode} | {sample['late']:,} | {sample['unknown']:,} "
                   f"| {sample['pins_ps']:,} | {sample['reset_ps']:,} | {sample['state_ps']:,} "
                   f"| {audit['paths_checked']:,} | {audit['wire_delays']:,} |")
            self.assertEqual(page.count(row), 1, row)


if __name__ == "__main__":
    unittest.main()
