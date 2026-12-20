"""Reconstruct the precise candidate and match each new group with a full run."""
import unittest

import combine
from prepare import REPO, git
from test_recent import read, tested_tree


class ReaderTests(unittest.TestCase):
    # Each suite adds one file to the previous suite. The intervening pages
    # matter because some tests read them from the checkout.
    batches = [
        ("reader", "recent", "test_fresh_reader.py", 4, 1, 6041),
        ("reader2", "reader", "test_fresh_reader_2.py", 8, 2, 2306),
    ]

    def test_only_one_new_test_file(self):
        for batch, previous, filename, *_ in self.batches:
            with self.subTest(batch=batch):
                data, prior = read(batch), read(previous)
                self.assertEqual(data["prior"], prior["base"])
                changed = git(REPO, "diff", "--name-status", "--no-renames", prior["base"], data["base"])
                self.assertEqual([line for line in changed.splitlines() if not line.endswith(".md")],
                                 ["A\tsw/tests/" + filename])
                self.assertEqual(data["test_blob"], git(REPO, "rev-parse", data["base"] + ":sw/tests/" + filename))
                self.assertEqual(data["tested_tree"], tested_tree(data["base"]))
                self.assertEqual(data["source"], prior["source"])
                self.assertEqual(git(REPO, "rev-parse", data["base"] + ":src"),
                                 git(REPO, "rev-parse", combine.BASE + ":src"))

    def test_complete_and_focused_runs(self):
        focused = dict(cases=269, chips=0, clocks=0)
        for batch, previous, _, cases, chips, clocks in self.batches:
            with self.subTest(batch=batch):
                data, prior = read(batch), read(previous)
                for key, extra in (("cases", cases), ("clocks", clocks), ("chips", chips)):
                    self.assertEqual(data["extra"][key], extra)
                    focused[key] += extra
                    self.assertEqual(data["focused"][key], focused[key])
                    for target in ("control", "combined"):
                        self.assertEqual(data[target]["replay"][key], prior[target]["replay"][key] + extra)
                for target in ("control", "combined"):
                    counts = prior[target]["results"]
                    self.assertEqual(data[target]["results"], dict(counts, passed=counts["passed"] + cases))
                for stream, group in (("frozen", data["control"]["replay"]), ("focused_frozen", data["focused"])):
                    check = data[stream]
                    self.assertEqual(check["differences"], 0)
                    self.assertEqual(check["binary_sha256"], read("concurrent")["trials"]["combined"]["binary_sha256"])
                    for field, key in (("test_rows", "cases"), ("chips", "chips"), ("clocks", "clocks")):
                        self.assertEqual(check[field], group[key])


if __name__ == "__main__":
    unittest.main()
