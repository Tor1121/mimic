"""The long exchange should pass at both extremes on every routed layout."""
import itertools
import json
from pathlib import Path
import unittest


LAB = Path(__file__).resolve().parent


class AllCorners(unittest.TestCase):
    def test_six_different_timing_files(self):
        data = json.loads((LAB / "delays/results.json").read_text())
        runs = data["exchange"]
        pairs = [(row["request"], row["corner"]) for row in runs]
        self.assertCountEqual(pairs, itertools.product([40, 47, 48], ["fast", "slow"]))
        self.assertEqual(len({row["sdf_sha256"] for row in runs}), len(runs))
        self.assertEqual(len({row["path_report_sha256"] for row in runs}), len(runs))
        for density in [40, 47, 48]:
            pair = [row for row in runs if row["request"] == density]
            self.assertEqual(pair[0]["nl_sha256"], pair[1]["nl_sha256"])
            for field in ("paths_checked", "wire_delays", "ignored_conditions", "ignored_check_blocks"):
                self.assertEqual(pair[0]["readback"][field], pair[1]["readback"][field], field)

    def test_reported_timing_matches_the_replay(self):
        page = (LAB.parents[1] / "docs/codex-experiment-2.md").read_text()
        table = page.split("### What changes when the wires take time?")[1].split("The latest change")[0]
        data = json.loads((LAB / "delays/results.json").read_text())
        for row in data["exchange"]:
            measurement = row["measurement"]
            events = measurement["events"]
            paths = row["readback"]
            self.assertEqual(events["cycles"], 1591)
            self.assertEqual(events["changes"], 1662)
            self.assertEqual(measurement["spi_samples"], 20280)
            numbers = [f'{row["request"]}%', row["corner"].title(),
                       f'{paths["paths_checked"]:,}', f'{paths["wire_delays"]:,}',
                       f'{events["latest_ps"] / 1000:.3f}', f'{events["max_skew_ps"] / 1000:.3f}',
                       f'{measurement["min_miso_stable_ps"] / 1000:.3f}']
            self.assertEqual(table.count("| " + " | ".join(numbers) + " |"), 1)


if __name__ == "__main__":
    unittest.main()
