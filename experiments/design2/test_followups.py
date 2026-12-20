"""Check the follow-up programs against the reference table on the frozen chip."""
from collections import Counter
import hashlib
import subprocess
import unittest

from compare_replay import summary
from prepare import REPO, git
from test_recent import read, tested_tree


class Followups(unittest.TestCase):
    def test_same_programs_and_counts(self):
        report = read("followups")
        path = "verif/heldout/second"
        tree = tested_tree(report["base"])
        self.assertEqual(tree, report["tested_tree"])
        self.assertEqual(report["source"], git(REPO, "rev-parse", tree + ":src"))
        for tree in (report["base"], tree):
            self.assertEqual(git(REPO, "rev-parse", tree + ":" + path), report["programs"])
        table = subprocess.check_output(
            ["git", "show", report["base"] + ":" + path + "/replay.tsv"], cwd=REPO)
        self.assertEqual(hashlib.sha256(table).hexdigest(), report["table_sha256"])
        rows = Counter()
        groups = {}
        for line in table.decode().splitlines():
            name, chips, clocks, result = line.split("\t")
            self.assertEqual(result, "identical")
            item = (name, int(chips), int(clocks))
            rows[item] += 1
            key = name.removeprefix(path + "/").split("/")[0]
            groups.setdefault(key, Counter())[item] += 1
        self.assertEqual({k: summary(v) for k, v in groups.items()}, report["groups"])
        self.assertEqual(len(groups), 8)
        self.assertEqual(summary(rows), report["totals"])
        frozen = report["frozen"]
        self.assertEqual(frozen["differences"], 0)
        self.assertEqual(frozen["binary_sha256"], read("concurrent")["trials"]["combined"]["binary_sha256"])
        for field, key in (("test_rows", "cases"), ("chips", "chips"), ("clocks", "clocks")):
            self.assertEqual(frozen[field], report["totals"][key])


if __name__ == "__main__":
    unittest.main()
