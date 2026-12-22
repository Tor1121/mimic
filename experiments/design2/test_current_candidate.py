"""The current replay must use the same patch as the layout and fault tests."""
import hashlib
import json
import subprocess
import sys
import unittest

from prepare import HERE, REPO, git
import review


class CurrentCandidate(unittest.TestCase):
    def setUp(self):
        self.now = json.loads((HERE / "combined/current-replay.json").read_bytes())
        self.earlier = json.loads((HERE / "combined/reader3.json").read_bytes())

    def test_exact_patch_for_the_new_pages(self):
        diff = subprocess.check_output([sys.executable, HERE / "review.py", "--current", "--patch"])
        self.assertEqual(hashlib.sha256(diff).hexdigest(), self.now["patch_sha256"])
        self.assertEqual(diff, review.build(self.earlier))
        self.assertEqual(self.now["source"], self.earlier["source"])
        self.assertEqual(git(REPO, "rev-parse", self.now["tested_tree"] + ":src"), self.now["source"])
        with self.assertRaisesRegex(ValueError, "checksum"):
            review.build(dict(self.now, patch_sha256="0" * 64))

    def test_unchanged_tests_and_programs(self):
        review.build(self.now)
        base, tree = self.now["base"], self.now["tested_tree"]
        self.assertEqual(git(REPO, "rev-parse", base + ":src"), self.now["frozen_source"])
        changed = git(REPO, "diff", "--name-status", "--no-renames", self.earlier["tested_tree"],
                      tree, "--", "sw", "src", "test", "verif")
        self.assertEqual(changed.splitlines(), ["A\tsw/tests/test_competition_pages.py",
                                                "A\tsw/tests/test_demo_clocks.py"])
        changes = git(REPO, "diff", "--name-status", "--no-renames", base, tree, "--",
                      "sw/examples", "sw/tests", "test", "verif/formal", "verif/lockstep",
                      "verif/replay", "verif/mutation", ":(glob)verif/layout/test*.py")
        self.assertTrue(changes)
        self.assertTrue(all(line.startswith("A\t") for line in changes.splitlines()))
        self.assertFalse(git(REPO, "diff", "--name-only", base, tree, "--", "sw/examples",
                             "verif/replay", "verif/mutation"))
