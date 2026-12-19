"""Do not confuse the three builds with an earlier attempt on the same RTL."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import combine
import guided
import routed
from prepare import REPO, git
from scorecard import blockers, check_identity


class NearPins(unittest.TestCase):
    def test_only_the_48_percent_placement_needs_the_extra_turns(self):
        rows = routed.RECORDS["near-pins"]["probes"]
        self.assertEqual([(r["request"], r["short_links"]) for r in rows],
                         [(40, 0), (47, 0), (48, 2)])
        for r in rows:
            self.assertTrue(r["same_def"])
            self.assertEqual(r["second_pass"], 0)
        self.assertEqual([{k: v for k, v in r.items() if k != "short_links"} for r in rows[:2]],
                         guided.SPEC["probes"])

    def test_guide_change_is_outside_src(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
            git(REPO, "read-tree", combine.BASE)
            combine.stage(REPO)
            guided.route(REPO)
            self.assertEqual(routed.route(REPO), routed.SPEC["source"])
            prior = routed.RECORDS["memory-pin"]
            self.assertEqual(prior["source"], routed.SPEC["source"])
            row = dict(request=48, src=prior["source"], staged_tree=prior["staged_tree"])
            with self.assertRaisesRegex(ValueError, "layout scripts"):
                check_identity(row, "routed", 48)
            self.assertIn("combined source", blockers(row))
            row["staged_tree"] = git(REPO, "write-tree")
            check_identity(row, "routed", 48)
            self.assertNotIn("combined source", blockers(row))
            self.assertIn("routed pin tests", blockers(row))
            git(REPO, "update-index", "--force-remove", "verif/layout/test_near_pins.py")
            with self.assertRaisesRegex(ValueError, "outside routing"):
                routed.check(REPO)


if __name__ == "__main__":
    unittest.main()
