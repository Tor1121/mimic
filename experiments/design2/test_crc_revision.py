"""The faster CRC must still be a dual CRC with the same software interface."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from compare_replay import all_additions
from prepare import BASE, CASES, REPO, REVISION, REVISIONS, git, stage


class SeedLogic(unittest.TestCase):
    def test_revise_only_the_crc_and_add_one_test(self):
        self.assertEqual(set(REVISIONS), {p.stem for p in REVISION.glob("*.patch")})
        self.assertEqual(all_additions("crcseed"), ["dual_crc", "crc_seed_paths"])
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
                git(REPO, "read-tree", BASE)
                source = stage(REPO, "crcseed")
                original = CASES["crc"]["timing"]["pins"]
                self.assertEqual(git(REPO, "diff", "--name-only", original["source"], source),
                                 "mimic_crc.v")
                self.assertEqual(git(REPO, "diff", "--cached", "--name-status", original["staged_tree"]),
                                 "M\tsrc/mimic_crc.v\nA\tsw/tests/test_crc_seed_paths.py")
