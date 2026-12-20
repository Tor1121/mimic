"""The single review patch is the entire tested change, with no edits to old tests."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from prepare import HERE, REPO, git
import review
from test_recent import read


class ReviewTests(unittest.TestCase):
    def test_patch_applies_without_touching_the_active_index(self):
        row = read("reader3")
        with TemporaryDirectory() as tmp, patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
            git(REPO, "read-tree", row["base"])
            original = git(REPO, "write-tree")
            result = subprocess.check_output([sys.executable, HERE / "review.py", "--patch"])
            self.assertEqual(git(REPO, "write-tree"), original)
            subprocess.run(["git", "apply", "--cached", "--whitespace=error", "-"],
                           input=result, cwd=REPO, check=True)
            self.assertEqual(git(REPO, "write-tree"), row["tested_tree"])
            edits = git(REPO, "diff", "--cached", "--diff-filter=M", "--name-only", row["base"])
            self.assertEqual(set(edits.splitlines()), {
                "src/config.json", "src/librelane_plugin_mimic_repair.py", "src/mimic_core.v",
                "src/mimic_mrx.v", "src/mimic_regs.vh", "src/mimic_repair.tcl",
                "sw/mimic/host.py", "sw/mimic/model.py", "sw/mimic/regs.py",
                "verif/layout/electrical.py", "verif/layout/follow.tcl",
                "verif/layout/minimum.py", "verif/layout/repair.py", "verif/layout/strength.py",
            })
            files = git(REPO, "diff", "--cached", "--name-only", row["base"])
            self.assertEqual(len(files.splitlines()), 40)

    def test_hardware_lines_in_the_notebook(self):
        row = read("reader3")
        review.build(row)
        changes = git(REPO, "diff", "--numstat", "--no-renames", row["base"], row["tested_tree"], "--", "src")
        page = (REPO / "docs/codex-experiment-2.md").read_text()
        table = page.split("### Which files would change on the chip?")[1].split("\n### ")[0]
        self.assertEqual(len(changes.splitlines()), 6)
        self.assertEqual(table.count("| `"), 6)
        for line in changes.splitlines():
            plus, minus, filename = line.split("\t")
            self.assertEqual(table.count(f"| `{Path(filename).name}` | {plus} | {minus} |"), 1)

    def test_wrong_source_or_record_is_rejected(self):
        row = read("reader3")
        for field, reason in [("source", "routing source"), ("tested_tree", "replayed tree")]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, reason):
                review.build(dict(row, **{field: "0" * 40}))


if __name__ == "__main__":
    unittest.main()
