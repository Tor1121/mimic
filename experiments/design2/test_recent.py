"""Tie the latest replay to both the unchanged tests and the routed circuit."""
from collections import Counter
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import combine
from compare_replay import summary
import guided
from prepare import HERE, REPO, git
import routed


def read(file):
    return json.loads((HERE / "combined" / (file + ".json")).read_bytes())


def tested_tree(base):
    """Rebuild the index with just the newer pages and tests added to the chip."""
    with TemporaryDirectory() as d, patch.dict(os.environ, GIT_INDEX_FILE=str(Path(d) / "index")):
        git(REPO, "read-tree", combine.BASE)
        combine.stage(REPO)
        guided.route(REPO)
        routed.route(REPO)
        git(REPO, "read-tree", "-i", "-m", combine.BASE, routed.SPEC["staged_tree"], base)
        return git(REPO, "write-tree")


class RecentTests(unittest.TestCase):
    def test_all_variants_replay_the_same_inputs(self):
        data = read("recent")
        earlier = read("concurrent")
        self.assertEqual(data["prior"], combine.BASE)
        self.assertEqual(data["base"], earlier["base"])
        self.assertEqual(data["routing_tree"], routed.SPEC["staged_tree"])
        self.assertEqual(data["source"], routed.SPEC["source"])
        self.assertEqual(data["tested_tree"], tested_tree(data["base"]))
        frozen = data["frozen"]
        self.assertEqual(frozen["differences"], 0)
        self.assertRegex(frozen["stream_manifest_sha256"], "^[0-9a-f]{64}$")
        self.assertEqual(dict(data["same_stream_on"], combined=frozen["binary_sha256"]),
                         {trial: row["binary_sha256"] for trial, row in earlier["trials"].items()})
        for key, field in (("test_rows", "cases"), ("chips", "chips"), ("clocks", "clocks")):
            self.assertEqual(frozen[key], data["control"]["replay"][field])

    def test_every_extra_case_is_accounted_for(self):
        data = read("recent")
        replay = read("checks")["replay"]
        self.assertEqual(data["new"], replay["new"])
        self.assertEqual(data["pinned"], replay["pinned"])
        self.assertEqual(data["deliberately_changed_models_excluded"], 43)
        pages = git(REPO, "diff", "--diff-filter=A", "--name-only", data["prior"],
                    data["base"], "--", "docs").splitlines()
        self.assertEqual(data["added_pages"], pages)
        names = ("links_lead_somewhere", "files_named_are_there", "program_sizes_are_the_assembler_s",
                 "the_number_of_whole_chip_tests", "the_usb_device_s_size", "tables_and_code_blocks_are_whole")
        checks = Counter((f"tests/test_docs.py::test_{name}[{page}]", 0, 0)
                         for page in pages for name in names)
        self.assertEqual(data["page_checks"], summary(checks))
        together = read("concurrent")["replay"]
        for label, old in (("control", "existing"), ("combined", "combined")):
            record = data[label]
            for field in ("cases", "chips", "clocks"):
                self.assertEqual(record["replay"][field],
                                 replay[old][field] + data["page_checks"][field] + together[field])
            self.assertEqual(record["results"], dict(passed=record["replay"]["cases"] - 32,
                                                     expected=32, skipped=0))
            self.assertRegex(record["replay"]["tests_sha256"], "^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
