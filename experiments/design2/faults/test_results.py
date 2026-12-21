"""Cross-check the saved page, notebook and all sites against the tested source."""
from collections import Counter
import copy
import unittest

import evidence as ev
import inventory
import report


class Ledger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = ev.read(report.DATA)

    def test_tied_to_source_and_report(self):
        ev.validate(self.record)
        self.assertEqual(report.PAGE.read_text(), report.render(self.record))

    def test_census(self):
        counts = report.summary(self.record)
        self.assertEqual(counts, Counter(invalid=1, standing=154, new=2, equivalent=4))
        self.assertEqual(len(self.record["previous"]), 72)
        self.assertEqual(len(self.record["controls"]), 20)
        total = len(self.record["edits"])
        missing = total - sum(counts.values())
        row = (f"| Two-feature diff | {total} | {counts['invalid']} | {counts['standing']} | "
               f"{counts['new']} | {counts['equivalent']} | {missing} |")
        for page in (report.PAGE, inventory.REPO / "docs/codex-experiment-2.md"):
            self.assertEqual(page.read_text().splitlines().count(row), 1, page)

    def test_external_and_internal_evidence_are_not_added_twice(self):
        classes = {}
        for row in self.record["edits"]:
            classes[row["index"]] = ev.verdict(row, self.record["controls"])
        self.assertEqual([i for i, v in classes.items() if v == "new"], [2, 91])
        self.assertEqual([i for i, v in classes.items() if v == "equivalent"], [99, 108, 122, 159])
        for i in (40, 53, 57, 146, 147, 150, 151):
            self.assertEqual(classes[i], "standing")
        self.assertEqual(classes[41], "invalid")

    def test_a_different_failure_cannot_substitute_for_a_missing_job(self):
        row = dict(index=40, verdict="caught", passed=["mrx", "test_lockstep.reset_state.flop"],
                   check="test_lockstep.random_lockstep.flop")
        ev.coverage(row, ["mrx"])
        for edit in (dict(check="test_lockstep.random_lockstep.latch"), dict(passed=["mrx"]),
                     dict(passed=row["passed"] + ["test_collisions.pins.latch"])):
            with self.assertRaises(ValueError):
                ev.coverage(dict(row, **edit), ["mrx"])

    def test_other_source_or_missing_case(self):
        for edit in (dict(source="unverified"), dict(base="unverified"),
                     dict(edits=self.record["edits"][1:])):
            with self.assertRaises(ValueError):
                ev.validate(dict(self.record, **edit))
        record = copy.deepcopy(self.record)
        record["edits"][0]["mutant_sha256"] = record["edits"][1]["mutant_sha256"]
        with self.assertRaises(ValueError):
            ev.validate(record)


if __name__ == "__main__":
    unittest.main()
