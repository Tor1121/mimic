"""Require the same frozen base, clean tests and model for each extra trial."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from prepare import BASE, CASES, EXTENSION, REPO, TRIALS, check_changes, feature_patch, git
from prove_legacy import ENABLE


class Extensions(unittest.TestCase):
    def test_extension_is_independent(self):
        names = set(CASES) - set(TRIALS)
        self.assertEqual(names, {p.stem for p in EXTENSION.glob("*.patch")})
        self.assertEqual(set(ENABLE), set(CASES))
        self.assertEqual(len(set(ENABLE.values())), len(CASES))
        for case in names:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                with patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
                    git(REPO, "read-tree", BASE)
                    git(REPO, "apply", "--cached", "--whitespace=error", feature_patch(case))
                    check_changes(REPO, case)
