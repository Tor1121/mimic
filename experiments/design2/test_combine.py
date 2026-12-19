"""Build the combined chip in a private index, including the tests of each feature."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from combine import BASE, REPO, SPEC, stage, together
from prepare import git


class Compose(unittest.TestCase):
    def test_common_edits(self):
        self.assertEqual(together(b"b\nc\n", [b"a\nb\nC\n", b"d\nb\nC\n"]),
                         b"a\nd\nb\nC\n")
        with self.assertRaisesRegex(ValueError, "replacements"):
            together(b"old", [b"one", b"two"])
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            together(b"a\nb\nc\n", [b"x\nc\n", b"a\ny\n"])

    def test_same_combined_tree_with_old_programs_and_tests(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
            git(REPO, "read-tree", BASE)
            self.assertEqual(stage(REPO), SPEC["source"])
            changes = git(REPO, "diff", "--cached", "--no-renames", "--name-status", BASE)
            old = {line[2:] for line in changes.splitlines() if not line.startswith("A\t")}
            self.assertEqual(old, {
                "sw/mimic/regs.py", "sw/mimic/host.py", "sw/mimic/model.py",
                "src/mimic_core.v", "src/mimic_regs.vh", "src/mimic_mrx.v",
                "src/config.json", "src/librelane_plugin_mimic_repair.py", "src/mimic_repair.tcl",
                "verif/layout/follow.tcl", "verif/layout/minimum.py", "verif/layout/strength.py",
                "verif/layout/repair.py",
            })
            for name in ("two_matches", "mrx48", "mrx_track", "match_while_receiving"):
                self.assertIn("A\tsw/tests/test_" + name + ".py", changes.splitlines())
            for name in ("address_and_frame", "two_matches", "mrx48", "mrx_track"):
                self.assertIn("A\tverif/lockstep/" + name + ".py", changes.splitlines())
            for name in ("combined_pins", "match_pins", "mrx48_pins", "mrx_track_pins"):
                self.assertIn("A\ttest/" + name + ".py", changes.splitlines())
            with self.assertRaisesRegex(ValueError, "clean index"):
                stage(REPO)
