"""A shortcut in the placement must keep the netlists and constraints identical."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from prepare import BASE, HERE, REPO, TRIALS, git, stage


class Bend(unittest.TestCase):
    def test_selected_repair_is_a_placement_only_change(self):
        raw = json.loads((HERE / "timing/bend.json").read_bytes())
        trials = TRIALS["queue"]["timing"]
        self.assertEqual(trials["bend"]["after"], "margin")
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
                git(REPO, "read-tree", BASE)
                self.assertEqual(stage(REPO, "queue", "bend"), raw["src"])
                self.assertEqual(git(REPO, "write-tree"), raw["staged_tree"])
                change = git(REPO, "diff", "--cached", "--name-status",
                             trials["margin"]["staged_tree"])
                self.assertEqual(change.splitlines(), [
                    "M\tsrc/mimic_repair.tcl", "A\tverif/layout/test_bend.py",
                ])
        before, after = raw["before_sha256"], raw["after_sha256"]
        self.assertEqual(set(before), {"def", "nl", "pnl", "sdc"})
        self.assertNotEqual(before["def"], after["def"])
        for key in ("nl", "pnl", "sdc"):
            self.assertRegex(before[key], r"^[0-9a-f]{64}$")
            self.assertEqual(before[key], after[key])
        self.assertEqual((raw["components"], raw["moved"]), (41790, 1))
        delta = raw["old_span_dbu"] - raw["new_span_dbu"]
        self.assertAlmostEqual(delta / raw["dbu_per_um"], 1167.96)


if __name__ == "__main__":
    unittest.main()
