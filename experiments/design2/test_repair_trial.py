"""Each routing trial must keep its own RTL, placement settings and tests."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from prepare import BASE, OPTIONS, REPO, git
from repair_trial import TRIALS, check, stage
import routed
from scorecard import check_identity


class TestRepairTrial(unittest.TestCase):
    def test_repeat_on_each_design(self):
        for trial, spec in TRIALS.items():
            with self.subTest(trial=trial), TemporaryDirectory() as tmp, \
                    patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
                git(REPO, "read-tree", BASE)
                self.assertEqual(stage(REPO, trial), spec["source"])
                row = dict(request=40, src=spec["source"], staged_tree=spec["staged_tree"])
                check_identity(row, trial, 40)
                with self.assertRaisesRegex(ValueError, "layout scripts"):
                    check_identity(dict(row, staged_tree=routed.SPEC["staged_tree"]), trial, 40)
                before = OPTIONS[spec["feature"]]["staged_tree"]
                diff = git(REPO, "diff", "--cached", "--name-only", before, "--", "src")
                self.assertEqual(diff.splitlines(), ["src/librelane_plugin_mimic_repair.py",
                                                     "src/mimic_repair.tcl"])
                self.assertFalse(git(REPO, "diff", "--cached", "--name-only", before,
                                     "--", "sw", "verif/formal", "test"))
                self.assertFalse(git(REPO, "diff", "--cached", "--name-only",
                                     routed.SPEC["staged_tree"], "--", "verif/layout/obstacle.py"))
                git(REPO, "update-index", "--force-remove", "src/config.json")
                with self.assertRaisesRegex(ValueError, "Outside the repair step"):
                    check(REPO, trial)


if __name__ == "__main__":
    unittest.main()
