"""Apply each trial to the frozen chip using a private index. Touch no working file."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from prepare import BASE, HERE, REPO, SOURCE, TRIALS, check_changes, git


class Trials(unittest.TestCase):
    def test_every_trial_builds_on_the_same_source_and_preserves_the_tests(self):
        self.assertEqual(git(REPO, "rev-parse", "HEAD:src"), SOURCE)
        self.assertEqual(set(TRIALS), {p.stem for p in HERE.glob("*.patch")})
        for case in TRIALS:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                index = str(Path(tmp) / "index")
                with patch.dict(os.environ, GIT_INDEX_FILE=index):
                    git(REPO, "read-tree", BASE)
                    git(REPO, "apply", "--cached", "--whitespace=error", HERE / (case + ".patch"))
                    check_changes(REPO, case)


if __name__ == "__main__":
    unittest.main()
