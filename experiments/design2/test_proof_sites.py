"""The single-edit proofs on the newer base locate faults by line and column."""
import ast
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from combine import BASE, REPO, SOURCE, SPEC, git, stage


def locations():
    script = git(REPO, "show", BASE + ":verif/mutation/unnoticed/step.py")
    sites, = [node.value for node in ast.parse(script).body
              if isinstance(node, ast.Assign) and any(t.id == "CASES" for t in node.targets
                                                      if isinstance(t, ast.Name))]
    return ast.literal_eval(sites)


def line_at(tree, block):
    return git(REPO, "show", f"{tree}:mimic_{block}.v").splitlines()


class ProofSites(unittest.TestCase):
    def test_fault_and_control_use_the_original_lines(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "index")):
            git(REPO, "read-tree", BASE)
            current = stage(REPO)
        affected = []
        checked = 0
        for block, entries in locations().items():
            old = line_at(SOURCE, block)
            first = line_at(SPEC["before_locations"]["source"], block)
            final = line_at(current, block)
            for site, (control, word, _) in entries.items():
                with self.subTest(block=block, site=site):
                    line = int(site.split(":")[0])
                    if any(first[k - 1] != old[k - 1] for k in (line, control)):
                        affected.append(block)
                    self.assertEqual(final[line - 1], old[line - 1])
                    self.assertEqual(final[control - 1], old[control - 1])
                    self.assertEqual(final[control - 1].count(word), 1)
                    checked += 1
        self.assertEqual(checked, 30)
        self.assertCountEqual(affected, ["core"] * 7 + ["mrx"])


if __name__ == "__main__":
    unittest.main()
