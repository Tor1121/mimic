"""Distinguish a changed guide from a changed placement and a reusable first route."""
import json
from pathlib import Path
import re
import unittest

LAB = Path(__file__).resolve().parent


class GuideChanges(unittest.TestCase):
    def test_database_changes_only_when_the_guide_pass_does_work(self):
        trials = json.loads((LAB / "timing/individual.json").read_text())
        results = json.loads((LAB / "timing/first_guides.json").read_text())
        self.assertEqual(set(results), set(trials))
        self.assertEqual(len({r["tool_sha256"] for r in results.values()}), 1)
        self.assertEqual(len({r["before"] for r in results.values()}), 5)
        for name, row in results.items():
            with self.subTest(trial=name):
                self.assertEqual(row["request"], 40)
                self.assertEqual(row["src"], trials[name]["source"])
                for key in ("before", "after", "repeat", "tool_sha256", "def_sha256", "log_sha256"):
                    self.assertRegex(row[key], r"^[0-9a-f]{64}$")
                self.assertEqual(row["before"], row["placement_sha256"])
                self.assertEqual(row["def_sha256"], row["after_def_sha256"])
                self.assertEqual(row["after"], row["repeat"])
                self.assertFalse(any(row["repeat_changes"].values()))
                changed = any(row["changes"].values())
                self.assertEqual(changed, row["before"] != row["after"])
                self.assertEqual(changed, name != "rxroute")

    def test_page_records_both_types_of_change(self):
        results = json.loads((LAB / "timing/first_guides.json").read_text())
        page = (LAB.parents[1] / "docs/codex-experiment-2.md").read_text()
        rows = re.findall(r"^\| `(\w+route)` \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$", page, re.M)
        self.assertCountEqual([r[0] for r in rows], results)
        for name, *printed in rows:
            record = results[name]["changes"]
            self.assertEqual(list(map(int, printed)), [record[k] for k in ("nets", "boxes", "new", "links")])


if __name__ == "__main__":
    unittest.main()
