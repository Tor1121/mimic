"""Match the replay evidence to the source trees and to the published counts."""
import json
import unittest

from prepare import HERE, REPO, SOURCE, TRIALS

NAMES = {"crc": "Two live CRCs", "queue": "Eight narrow receives",
         "fifth": "Fifth machine", "match": "Second comparison", "store": "Two frame buffers"}


class ReplayRecords(unittest.TestCase):
    def test_same_clocks_on_five_different_simulators(self):
        log = json.loads((HERE / "software.json").read_text())
        self.assertEqual(log["frozen_source"], SOURCE)
        self.assertEqual(log["trials"].keys(), TRIALS.keys())
        rows = (REPO / "docs/codex-experiment-2.md").read_text().splitlines()
        old = log["existing"]
        streams = set()
        simulators = set()
        for name, trial in log["trials"].items():
            self.assertEqual(trial["src"], TRIALS[name]["source"])
            run = trial["frozen_model"]
            self.assertEqual(run["differences"], 0)
            self.assertEqual(run["test_rows"], old["cases"])
            for field in ("chips", "clocks"):
                self.assertEqual(run[field], old[field])
            streams.add(run["stream_manifest_sha256"])
            simulators.add(run["binary_sha256"])
            new = trial["added"]
            self.assertGreater(new["clocks"], 0)
            row = f'| {NAMES[name]} | {new["cases"]} | {new["chips"]} | {new["clocks"]:,} |'
            self.assertEqual(rows.count(row), 1)
        self.assertEqual(len(streams), 1)
        self.assertEqual(len(simulators), len(TRIALS))


if __name__ == "__main__":
    unittest.main()
