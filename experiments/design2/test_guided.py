"""Verify the guide step runs automatically before routing the combined chip."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import combine
import guided
from prepare import REPO, git


class GuidedLayout(unittest.TestCase):
    def test_guide_and_hold_repair_use_the_same_combined_circuit(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
            git(REPO, "read-tree", combine.BASE)
            combine.stage(REPO)
            self.assertEqual(guided.route(REPO), guided.SPEC["source"])
            plugin = git(REPO, "show", ":src/librelane_plugin_mimic_repair.py")
            self.assertIn("AvoidSRAM(self.config, state_in)", plugin)
            self.assertIn("routed = self.probe(adjusted, build)", plugin)
            self.assertIn("hold=True, follow=True, reserve=True)", plugin)
            self.assertNotIn("self.probe(state_in, build)", plugin)
            git(REPO, "update-index", "--force-remove", "src/mimic_core.v")
            with self.assertRaisesRegex(ValueError, "outside routing"):
                guided.check(REPO)


if __name__ == "__main__":
    unittest.main()
