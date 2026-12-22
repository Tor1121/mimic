"""Even when totals agree a changed replay must not count as the old test."""
from collections import Counter
import json
from pathlib import Path
import unittest

from candidate_a import suite_delta
from compare_replay import summary


class ReplayUpdate(unittest.TestCase):
    def setUp(self):
        self.original = Counter({("tests/test_core.py::test_pin", 1, 70): 1})
        self.added = Counter({("tests/test_witness.py::test_new", 1, 120): 1})
        self.base = summary(self.original)

    def test_each_new_case_once_and_all_old_cases_identical(self):
        both = self.original + self.added
        names = {k[0] for k in self.added}
        self.assertEqual(suite_delta.witness(both, self.base, names), self.added)
        for bad in (self.original, self.added, both + self.original, both + self.added,
                    both + Counter({("tests/test_unknown.py::test", 0, 0): 1}),
                    Counter({("tests/test_core.py::test_pin", 1, 69): 1,
                             ("tests/test_witness.py::test_new", 1, 121): 1})):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                suite_delta.witness(bad, self.base, names)


class SavedRuns(unittest.TestCase):
    def test_totals_include_each_new_case_once(self):
        lab = Path(__file__).resolve().parent
        receipt = json.loads((lab / "candidate_a/software.json").read_bytes())
        old = json.loads((lab / "combined/current-replay.json").read_bytes())
        page = (lab.parents[1] / "docs/codex-experiment-2.md").read_text().splitlines()
        self.assertEqual(receipt["identity"], suite_delta.stage.spec())
        self.assertEqual(receipt["simulators"], old["paired"])
        self.assertEqual(receipt["new_options"], old["feature_cases"]["replay"])
        extra = receipt["control"]["added"]
        self.assertEqual(extra, receipt["candidate"]["added"])
        self.assertEqual([extra[k] for k in ("cases", "chips", "clocks")], [6, 1, 83024])
        for which, prior, title in (("control", "control", "Original model, both circuits"),
                                    ("candidate", "combined", "Candidate model and circuit")):
            case = receipt[which]
            r, totals = case["replay"], case["results"]
            for k in ("cases", "chips", "clocks"):
                self.assertEqual(r[k], old[prior]["replay"][k] + extra[k])
            self.assertEqual(totals["passed"] + totals["xfailed"], r["cases"])
            self.assertEqual((totals["xfailed"], totals["skipped"], case["deliberately_different_models"]),
                             (32, 0, 43))
            line = (f"| {title} | {case['files']} | {totals['passed']:,} | {totals['xfailed']} | "
                    f"{case['cases_with_clocks']:,} | {r['chips']:,} | {r['clocks']:,} | 0 |")
            self.assertEqual(page.count(line), 1, line)


if __name__ == "__main__":
    unittest.main()
