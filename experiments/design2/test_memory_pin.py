"""Check the address fix in isolation, including the inputs of the failed run."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import combine
import guided
import routed
from prepare import REPO, git


class MemoryPin(unittest.TestCase):
    def test_same_input_database_as_the_guide_trial(self):
        record = routed.RECORDS["memory-pin"]
        probe, = (p for p in guided.SPEC["probes"] if p["request"] == record["failed_request"])
        self.assertEqual(record["input_odb_sha256"], probe["placement_odb_sha256"])
        self.assertGreater(record["slew_ns"], record["slew_limit_ns"])
        self.assertGreater(record["before_repair"]["slew"], 0)

    def test_repair_keeps_the_macro_and_circuit_unchanged(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
            git(REPO, "read-tree", combine.BASE)
            combine.stage(REPO)
            guided.route(REPO)
            self.assertEqual(routed.route(REPO, "memory-pin"), routed.RECORDS["memory-pin"]["source"])
            git(REPO, "update-index", "--force-remove", "src/mimic_core.v")
            with self.assertRaisesRegex(ValueError, "outside routing"):
                routed.check(REPO, "memory-pin")


if __name__ == "__main__":
    unittest.main()
