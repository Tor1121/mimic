"""The extra timing pass must leave every gate description and program alone."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from prepare import BASE, CASES, REPO, git, stage


class Sizing(unittest.TestCase):
    def test_only_follow_and_test(self):
        for case in ("rxfast", "queue"):
            trial = CASES[case]
            before = trial if case == "rxfast" else trial["timing"]["pins"]
            after = trial["timing"]["margin"]
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                with patch.dict(os.environ, GIT_INDEX_FILE=str(Path(temp) / "index")):
                    git(REPO, "read-tree", BASE)
                    self.assertEqual(stage(REPO, case, "margin"), before["source"])
                    self.assertEqual(git(REPO, "write-tree"), after["staged_tree"])
                    paths = git(REPO, "diff", "--cached", "--name-status", before["staged_tree"])
                    self.assertEqual(paths.splitlines(), [
                        "M\tverif/layout/follow.tcl", "M\tverif/layout/strength.py",
                        "A\tverif/layout/test_margin.py",
                    ])
                    self.assertIn("balance_paths [follow_paths $changed]",
                                  git(REPO, "show", ":verif/layout/strength.py"))
