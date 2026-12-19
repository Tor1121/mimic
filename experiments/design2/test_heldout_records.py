"""Check held-out clock totals and the identity of all five replay simulators."""
import json
import unittest

from compare_replay import load, summary
from prepare import HERE, REPO, TRIALS


class HeldOutRecords(unittest.TestCase):
    def test_rounds(self):
        data = json.loads((HERE / "heldout.json").read_text())
        regular = json.loads((HERE / "software.json").read_text())
        existing = data["existing"]
        logs = REPO / "verif/replay"
        self.assertEqual(existing["round_3"], summary(load(logs / "heldout3-2026-12-14.tsv")))
        earlier = summary(load(logs / "heldout-2026-12-13.tsv"))
        self.assertEqual(existing["rounds_1_2"]["cases"], earlier["cases"] + 5)
        page = (REPO / "docs/codex-experiment-2.md").read_text().splitlines()
        for key, rounds in (("rounds_1_2", "First and second"), ("round_3", "Third")):
            r = existing[key]
            self.assertIn(f'| {rounds} | {r["cases"]} | {r["chips"]} | {r["clocks"]:,} | 0 |', page)
        self.assertEqual(data["trials"].keys(), TRIALS.keys())
        digests = set()
        for name, trial in data["trials"].items():
            for field in ("cases", "chips", "clocks"):
                total = sum(part[field] for part in existing.values())
                self.assertEqual(trial["test_rows" if field == "cases" else field], total)
            self.assertEqual(trial["differences"], 0)
            simulator = regular["trials"][name]["frozen_model"]["binary_sha256"]
            self.assertEqual(trial["binary_sha256"], simulator)
            digests.add(trial["stream_manifest_sha256"])
        self.assertEqual(len(digests), 1)


if __name__ == "__main__":
    unittest.main()
