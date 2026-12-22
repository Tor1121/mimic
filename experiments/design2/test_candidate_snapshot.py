"""Check that the pinned software suite, fault list and routed chip used the same design."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from candidate_a import stage


LAB = Path(__file__).resolve().parent


def read(path):
    return json.loads((LAB / path).read_bytes())


def git(*args, **kwargs):
    return stage.git(*args, **kwargs).decode().strip()


class Snapshot(unittest.TestCase):
    def test_rebuild_from_published_files_only(self):
        ids = stage.spec()
        self.assertEqual(git("rev-parse", ids["base"] + "^{tree}"), ids["control"])
        self.assertEqual(git("rev-parse", ids["control"] + ":src"), ids["control_src"])
        # stage.patch also rebuilds the earlier index from the two feature
        # patches. Neither intermediate tree has to exist in a fresh clone.
        changes = stage.patch()
        with TemporaryDirectory() as directory, patch.dict(os.environ, GIT_INDEX_FILE=directory + "/index"):
            git("read-tree", ids["base"])
            git("apply", "--cached", "--whitespace=error", "-", data=changes)
            self.assertEqual(git("write-tree"), ids["tree"])
            self.assertEqual(git("write-tree", "--prefix=src/"), ids["src"])
            files = git("diff", "--cached", "--name-status", "--no-renames", ids["base"]).splitlines()

        # Layout scripts and their tests share the same folder.
        allowed = {"src/config.json", "src/librelane_plugin_mimic_repair.py", "src/mimic_core.v",
                   "src/mimic_mrx.v", "src/mimic_regs.vh", "src/mimic_repair.tcl",
                   "sw/mimic/host.py", "sw/mimic/model.py", "sw/mimic/regs.py",
                   "verif/layout/electrical.py", "verif/layout/follow.tcl", "verif/layout/minimum.py",
                   "verif/layout/repair.py", "verif/layout/strength.py"}
        self.assertEqual({line for line in files if not line.startswith("A\t")}, {"M\t" + f for f in allowed})
        self.assertEqual(len(files), 40)

        checks = read("combined/current-checks.json")
        self.assertEqual((checks["source"], checks["patch_sha256"]), (ids["src"], ids["patch_sha256"]))
        for path in ("src", "sw/mimic", "sw/examples", "test", "verif", "Makefile", "flow/sdf"):
            with self.subTest(path=path):
                self.assertEqual(git("rev-parse", checks["tested_tree"] + ":" + path),
                                 git("rev-parse", ids["tree"] + ":" + path))
        self.assertEqual(git("diff", "--name-only", checks["tested_tree"], ids["tree"], "--", "sw/tests"),
                         "sw/tests/test_witness.py")

        faults = read("faults/evidence.json")
        later = read("candidate_a/proof-view.json")
        self.assertEqual(faults["source"], ids["src"])
        self.assertEqual(later["src"], ids["src"])
        for base in (faults["base"], later["tests"]):
            self.assertEqual(git("rev-parse", base + ":src"), ids["control_src"])
            self.assertEqual(git("rev-parse", base + ":verif/mutation"),
                             git("rev-parse", ids["tree"] + ":verif/mutation"))


if __name__ == "__main__":
    unittest.main()
