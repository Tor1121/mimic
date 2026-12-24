# SPDX-License-Identifier: Apache-2.0
"""Verify the portable evidence and exercise the checks with damaged copies."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from inventory import HERE, snapshot
from report import assess, render, suites


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((HERE / "evidence.json").read_bytes())
        root, cls.gen, cls.edits = cls.enterClassContext(snapshot())
        # Keep the isolated model inside this test. A separate snapshot
        # may be used by other tests in the same interpreter.
        with patch.dict(sys.modules):
            for module in list(sys.modules):
                if module == "mimic" or module.startswith("mimic."):
                    del sys.modules[module]
            with tempfile.TemporaryDirectory() as tmp:
                cls.cases = list(suites(root, cls.edits, Path(tmp)))

    def resolve(self, data):
        return assess(data, self.gen, self.edits, self.cases)

    def test_report(self):
        decisions = self.resolve(self.data)
        self.assertEqual(render(decisions, self.edits), (HERE / "results.md").read_text())
        self.assertEqual(len(decisions), 226)
        for n, expected in ((120, "left-out"), (51, "direct"), (198, "repeat-round")):
            verdict, suite, row = decisions[n]
            self.assertEqual((verdict, suite, row["case"]), ("caught", "run", expected))
        for n, expected, clock in ((175, "later-wait", 40), (178, "branch-wait", 64)):
            self.assertEqual(self.data["suites"]["run"]["records"][n]["verdict"], "open")
            verdict, suite, row = decisions[n]
            self.assertEqual((verdict, suite, row["case"], row["cycle"]),
                             ("caught", "targeted", expected, clock))
            self.assertEqual((row["channel"], row["want"], row["got"]),
                             ("read", "00000000", "10000000"))
        self.assertEqual({n for n, (v, *_rest) in decisions.items() if v == "build"},
                         {22, 28, 29, 30, 135, 213, 221})
        self.assertEqual({n for n, (v, *_rest) in decisions.items() if v == "equivalent"},
                         {27, 49, 50, 136, 137, 138, 139})
        self.assertEqual(sum(v == "caught" for v, *_ in decisions.values()), 212)

    def test_simulation(self):
        for path, wrong in (
            (("recipe", "cycles"), 4000), (("recipe", "source"), "wrong"),
            (("records", 0, "verdict"), "open"), (("records", 1, "passed"), []),
            (("records", 1, "mutant_sha256"), "wrong"), (("records", 51, "index"), 3),
            (("records", 51, "cycle"), 140), (("records", 51, "want"), "00000000"),
            (("records", 120, "got"), "00010000"), (("records", 120, "got"), "0000001x"),
            (("terminations", "28"), "Warning only"),
        ):
            with self.subTest(path=path, wrong=wrong):
                data = deepcopy(self.data)
                parent = data["suites"]["run"]
                for field in path[:-1]:
                    parent = parent[field]
                parent[path[-1]] = wrong
                with self.assertRaises(ValueError):
                    self.resolve(data)

    def test_targeted(self):
        for key, bad in (("case", "wrong"), ("cycle", 41), ("got", "00000000"),
                         ("passed", []), ("row", "0" * 32)):
            with self.subTest(key=key):
                data = deepcopy(self.data)
                data["suites"]["targeted"]["records"][1][key] = bad
                with self.assertRaises(ValueError):
                    self.resolve(data)

    def test_missing(self):
        for suite in self.data["suites"]:
            records = self.data["suites"][suite]["records"]
            for index in (0, len(records) - 1):
                data = deepcopy(self.data)
                del data["suites"][suite]["records"][index]
                with self.assertRaises(ValueError):
                    self.resolve(data)

    def test_proof(self):
        for mode in self.data["proofs"]:
            for path, wrong in (
                (("cells",), mode == "silent"),
                (("edits", "27", "mutant_sha256"), "wrong"),
                (("edits", "50", "reset_differences"), ["held_valid"]),
                (("checks", "core-sample", "private"), 1),
                (("checks", "sm0-valid", "negative_controls"), 1),
                (("checks", "sm3-payload", "sat_pass"), 0),
            ):
                with self.subTest(mode=mode, path=path):
                    data = deepcopy(self.data)
                    parent = data["proofs"][mode]
                    for field in path[:-1]:
                        parent = parent[field]
                    parent[path[-1]] = wrong
                    with self.assertRaises(ValueError):
                        self.resolve(data)


if __name__ == "__main__":
    unittest.main()
