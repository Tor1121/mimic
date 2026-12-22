"""Every original program must have the same case, chip and clock counts."""
from collections import Counter
import unittest

from replay_files import records


class ReplayFiles(unittest.TestCase):
    def test_the_same_totals_cannot_hide_different_tests(self):
        control = Counter({("tests/test_control.py::test_early", 1, 8): 1,
                           ("tests/test_control.py::test_late", 1, 31): 1})
        more = Counter({("tests/test_extra.py::test_quiet", 0, 0): 1,
                        ("tests/test_extra.py::test_busy", 2, 20): 1})
        candidate = control + more
        result = records(control, candidate, ["extra"]).splitlines()
        self.assertEqual(result[1].split("\t")[:-1], ["both", "test_control.py", "2", "2", "2", "39"])
        self.assertEqual(result[2].split("\t")[:-1], ["new", "test_extra.py", "2", "1", "2", "20"])
        swapped = Counter({("tests/test_control.py::test_early", 1, 31): 1,
                           ("tests/test_control.py::test_late", 1, 8): 1})
        for wrong in (swapped + more, candidate + control, control, more):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                records(control, wrong, ["extra"])


class PublishedReplay(unittest.TestCase):
    def setUp(self):
        import csv
        import json
        from prepare import HERE

        self.root = HERE / "combined"
        self.receipt = json.loads((self.root / "current-replay.json").read_bytes())
        self.prev = json.loads((self.root / "reader3.json").read_bytes())
        with (self.root / "replay-files.tsv").open() as fp:
            self.rows = list(csv.DictReader(fp, delimiter="\t"))

    def test_every_file_on_each_chip(self):
        import hashlib
        from prepare import git, REPO
        import review

        rec = self.receipt
        review.build(rec)
        data = (self.root / "replay-files.tsv").read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), rec["files_sha256"])
        for row in self.rows:
            self.assertIn(row["scope"], ("both", "new"))
            self.assertRegex(row["tests_sha256"], r"^[0-9a-f]{64}$")
            self.assertLessEqual(int(row["with_clocks"]), int(row["cases"]))
            self.assertLessEqual(int(row["with_clocks"]), int(row["chips"]))
            self.assertEqual(bool(int(row["clocks"])), bool(int(row["with_clocks"])))
        for key, tree in (("control", rec["base"]), ("combined", rec["tested_tree"])):
            files = git(REPO, "ls-tree", "--name-only", tree + ":sw/tests").splitlines()
            rows = [r for r in self.rows if key == "combined" or r["scope"] == "both"]
            self.assertEqual(sorted(r["file"] for r in rows),
                             sorted(f for f in files if f.startswith("test_") and f.endswith(".py")))
            self.assertEqual(len(rows), rec[key]["files"])
            self.assertEqual(rec[key]["cases_with_clocks"], sum(int(r["with_clocks"]) for r in rows))
            for field in ("cases", "chips", "clocks"):
                self.assertEqual(rec[key]["replay"][field], sum(int(r[field]) for r in rows))
                self.assertEqual(rec[key]["replay"][field],
                                 self.prev[key]["replay"][field] + rec["extra"][field])
            self.assertEqual(rec[key]["batches"], 16)
            self.assertEqual(rec[key]["deliberately_different_models"], 43)
            counts = rec[key]["results"]
            self.assertEqual(sum(counts.values()), rec[key]["replay"]["cases"])
            self.assertEqual((counts["skipped"], counts["expected"]), (0, 32))

    def test_the_new_pages_do_not_account_for_the_extra_clocks(self):
        rec = self.receipt
        changed = rec["extra_files"].keys()
        pages = [r for r in self.rows if "sw/tests/" + r["file"] in changed]
        self.assertEqual(len(pages), len(changed))
        self.assertEqual(sum(int(r["cases"]) for r in pages), 20)
        self.assertEqual(sum(int(r["chips"]) + int(r["clocks"]) for r in pages), 0)
        added = [r for r in self.rows if r["scope"] == "new"]
        self.assertEqual([r["file"] for r in added],
                         [f"test_{m}.py" for m in rec["feature_cases"]["modules"]])
        for k in ("cases", "chips", "clocks"):
            self.assertEqual(sum(int(r[k]) for r in added), rec["feature_cases"]["replay"][k])
            self.assertEqual(rec["combined"]["replay"][k] - rec["control"]["replay"][k],
                             rec["feature_cases"]["replay"][k])

    def test_it_really_was_a_two_chip_run(self):
        import hashlib

        rec = self.receipt
        pair = rec["paired"]
        self.assertEqual(pair["differences"], 0)
        self.assertNotEqual(pair["frozen_sha256"], pair["candidate_sha256"])
        self.assertEqual(pair["candidate_sha256"], self.prev["frozen"]["binary_sha256"])
        self.assertEqual(pair["candidate_sha256"], rec["combined"]["binary_sha256"])
        self.assertEqual(pair["source_sha256"],
                         hashlib.sha256((self.root / "replay_both.c").read_bytes()).hexdigest())
        same, candidate, frozen = pair["controls"]
        self.assertEqual(same, "2 clocks identical")
        for chip, msg, got, want in (("frozen", frozen, 0, 2), ("candidate", candidate, 2, 0)):
            self.assertTrue(msg.startswith(chip + " replay failed "))
            self.assertTrue(msg.endswith(f"clock 1: read of 0x69: the Verilog answers 0x{got:08x}, "
                                         f"the model answered 0x{want:08x}"))


if __name__ == "__main__":
    unittest.main()
