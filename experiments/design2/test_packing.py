"""The third feature leaves the route settings, programs and proof locations alone."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import combine
import guided
import packing
from prepare import REPO, SOURCE, git
import routed
from test_proof_sites import line_at, locations


class PackingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as folder, patch.dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "index")):
            git(REPO, "read-tree", combine.BASE)
            combine.stage(REPO)
            guided.route(REPO)
            routed.route(REPO)
            cls.source = packing.add_queues(REPO)
            cls.tree = git(REPO, "write-tree")

    def test_only_the_expected_changes(self):
        self.assertEqual(self.source, packing.SPEC["source"])
        self.assertEqual(self.tree, packing.SPEC["staged_tree"])
        diff = git(REPO, "diff", "--no-renames", "--name-status", routed.SPEC["staged_tree"], self.tree)
        self.assertCountEqual(diff.splitlines(), [
            "M\tsrc/mimic_core.v", "M\tsrc/mimic_fifo.v", "M\tsrc/mimic_regs.vh",
            "M\tsw/mimic/host.py", "M\tsw/mimic/model.py", "M\tsw/mimic/regs.py",
            "A\tsw/tests/test_address_log.py", "A\tsw/tests/test_packed_rx.py",
            "A\ttest/packed_rx_pins.py", "A\tverif/formal/packed_rx.sby",
            "A\tverif/formal/packed_rx.v", "A\tverif/layout/test_report_pin.py",
            "A\tverif/lockstep/packed_rx.py",
        ])

    def test_the_faults_and_controls_still_point_to_the_same_text(self):
        count = 0
        for block, entries in locations().items():
            old = line_at(SOURCE, block)
            new = line_at(self.source, block)
            for site, (control, word, _) in entries.items():
                with self.subTest(block=block, site=site):
                    location = int(site.split(":")[0])
                    for i in (location, control):
                        self.assertEqual(new[i - 1], old[i - 1])
                    self.assertEqual(new[control - 1].count(word), 1)
                    count += 1
        self.assertEqual(count, 30)


if __name__ == "__main__":
    unittest.main()
