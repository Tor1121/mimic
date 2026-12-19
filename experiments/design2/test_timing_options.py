"""Every timing change leaves the RTL, model, programs and old tests alone."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from prepare import BASE, HERE, REPO, TRIALS, apply_timing, git


class TimingOptions(unittest.TestCase):
    def test_repair_changes_only_the_flow(self):
        options = {(case, name) for case, item in TRIALS.items() for name in item.get("timing", {})}
        self.assertEqual({name for _, name in options}, {p.stem for p in (HERE / "timing").glob("*.patch")})
        for case, name in sorted(options):
            with self.subTest(case=case, name=name), tempfile.TemporaryDirectory() as folder:
                with patch.dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "index")):
                    git(REPO, "read-tree", BASE)
                    git(REPO, "apply", "--cached", "--whitespace=error", HERE / (case + ".patch"))
                    apply_timing(REPO, case, name)
                    changes = git(REPO, "diff", "--cached", "--name-only", TRIALS[case]["staged_tree"])
                    self.assertTrue(changes)
                    self.assertFalse(any(s.startswith("sw/") or s.endswith((".v", ".vh", ".sv"))
                                         for s in changes.splitlines()))
