"""Separate the extra runs from the pinned suite and bind them to the two checkouts."""
import json
from pathlib import Path
import unittest

from candidate_a import after_freeze


HERE = Path(__file__).resolve().parent


class LaterTests(unittest.TestCase):
    def test_the_complete_three_groups_on_the_later_revision(self):
        data = json.loads((HERE / "candidate_a/after-freeze.json").read_bytes())
        self.assertEqual(data["revision"], after_freeze.proof_view.REVISION)
        self.assertEqual(set(data["trees"]), {"control", "candidate"})
        self.assertEqual(len(set(data["trees"].values())), 2)
        for tree in data["trees"].values():
            self.assertRegex(tree, "^[0-9a-f]{40}$")
        self.assertEqual(set(data["tests"]), set(after_freeze.TESTS))
        page = (HERE.parents[1] / "docs/codex-experiment-2.md").read_text().splitlines()
        for key, title in (("new", "Two new software files"), ("docs", "Updated page checks"),
                           ("paired", "Paired-board simulation")):
            run = data["tests"][key]
            self.assertRegex(run["tests_sha256"], "^[a-f0-9]{64}$")
            self.assertGreater(run["cases"], 0)
            self.assertEqual(run["clocks"] > 0, key != "docs")
            line = f"| {title} | {run['cases']:,} | {run['chips']:,} | {run['clocks']:,} | 0 |"
            self.assertEqual(page.count(line), 1, line)


if __name__ == "__main__":
    unittest.main()
