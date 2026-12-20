"""Page checks must leave all simulated inputs and responses intact."""
import unittest
from pathlib import Path

from prepare import REPO, git
from test_recent import read, tested_tree


class PageChecks(unittest.TestCase):
    def test_pages_and_one_group_of_assertions(self):
        old, new = read("reader2"), read("reader3")
        self.assertEqual(new["prior"], old["base"])
        delta = git(REPO, "diff", "--name-status", "--no-renames", old["base"], new["base"])
        self.assertEqual([line for line in delta.splitlines() if not line.endswith(".md")],
                         ["A\tsw/tests/test_clock_claims.py"])
        self.assertEqual(new["tested_tree"], tested_tree(new["base"]))
        self.assertEqual(new["test_blob"], git(REPO, "rev-parse", new["base"] + ":sw/tests/test_clock_claims.py"))
        self.assertEqual(new["source"], old["source"])
        self.assertEqual(new["extra"]["cases"], 11)
        self.assertEqual(new["extra"]["chips"], 0)
        self.assertEqual(new["extra"]["clocks"], 0)

    def test_same_recorded_clocks(self):
        old, new = read("reader2"), read("reader3")
        for group in ("frozen", "focused_frozen"):
            self.assertEqual(new[group], dict(old[group], test_rows=old[group]["test_rows"] + 11))
        page = (Path(REPO) / "docs/codex-experiment-2.md").read_text()
        for group, title in [("combined", "Both features"), ("control", "Frozen")]:
            result = new[group]["results"]
            self.assertEqual(result, dict(old[group]["results"], passed=old[group]["results"]["passed"] + 11))
            count = new[group]["replay"]
            for key in ("chips", "clocks"):
                self.assertEqual(count[key], old[group]["replay"][key])
            self.assertEqual(count["cases"], sum(result.values()))
            row = (f'| [`{new["base"][:7]}`](../experiments/design2/combined/reader3.json) | {title} | '
                   f'{result["passed"]:,} | 32 | 0 | {count["chips"]:,} | {count["clocks"]:,} |')
            self.assertEqual(page.count(row), 1)


if __name__ == "__main__":
    unittest.main()
