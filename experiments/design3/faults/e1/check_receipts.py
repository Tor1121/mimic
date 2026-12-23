#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check good receipts, then require rejection of independent corruptions."""
import copy
import json
import unittest

from source import HERE, snapshot
from verify import anchor_table, anchors_ok, assess, inputs, pin_expectations, summary, terminator
from vectors import Row


class TestE1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        context = snapshot()
        root, cls.gen, cls.edits, cls.lines = context.__enter__()
        cls.addClassCleanup(context.__exit__, None, None, None)
        cls.runs = list(inputs(root, cls.edits))
        cls.data = json.loads((HERE / "evidence.json").read_bytes())

    def check(self, data):
        return assess(data, self.gen, self.edits, self.lines, self.runs)

    def bad(self, change):
        data = copy.deepcopy(self.data)
        change(data)
        with self.assertRaises((KeyError, ValueError)):
            self.check(data)

    def test_positive(self):
        results = self.check(self.data)
        self.assertEqual(len(results), 120)
        self.assertEqual(summary(results, self.edits), (HERE / "results.md").read_text())
        _, _, rows, _, anchors = self.runs[0]
        self.assertEqual(anchor_table(rows, anchors), (HERE / "anchors.tsv").read_text())

    def test_identity(self):
        self.bad(lambda d: d["lines"]["mimic_sm.v"].pop())
        self.bad(lambda d: d["suites"]["run"]["recipe"].update(base="0" * 40))
        self.bad(lambda d: d["suites"]["run"]["recipe"].update(vectors="0" * 64))
        self.bad(lambda d: d["suites"]["run"]["recipe"]["captures"].pop("raw.txt"))
        self.bad(lambda d: d["suites"]["run"]["records"][6].update(mutant_sha256="0" * 64))

    def test_control(self):
        self.bad(lambda d: d["suites"]["run"]["records"][0]["passed"].pop())
        self.bad(lambda d: d["suites"]["run"]["records"][0].update(verdict="open"))
        self.bad(lambda d: d["suites"]["guard"]["terminals"].update({"0": "D3PASS 0"}))

    def test_coverage(self):
        self.bad(lambda d: d["suites"]["run"]["records"].pop())
        self.bad(lambda d: d["suites"]["run"]["records"][12].update(index=11))
        self.bad(lambda d: d["suites"]["run"]["terminals"].pop("7"))
        self.bad(lambda d: d["suites"].pop("guard"))

    def test_witness(self):
        def damaged(data, field):
            row = next(r for r in data["suites"]["run"]["records"] if r["verdict"] == "caught")
            row[field] = {"cycle": 0, "got": row["want"], "case": "other",
                          "row": "0"*32, "want": row["got"]}[field]
        for key in ("cycle", "got", "case", "row", "want"):
            with self.subTest(key=key):
                self.bad(lambda d: damaged(d, key))

    def test_proof_and_guard(self):
        self.bad(lambda d: d["proofs"].pop("cells"))
        self.bad(lambda d: d["proofs"]["cells"]["machines"].pop())
        self.bad(lambda d: d["proofs"]["plain"]["machines"][1]["terminals"].pop(0))
        self.bad(lambda d: d["proofs"]["plain"]["machines"][2]["terminals"].pop())
        self.bad(lambda d: d["proofs"]["plain"]["machines"][3].update(private=1))
        self.bad(lambda d: d["suites"]["guard"]["records"][1].update(case="restart-before-switch"))

    def test_timeout_and_recovery(self):
        key = "parts/1176-4963"
        self.bad(lambda d: d["suites"].pop(key))
        self.bad(lambda d: d["suites"][key]["recipe"].update(range=[1175, 4963]))
        self.bad(lambda d: d["suites"][key]["records"][1].update(reason="simulation error None"))
        self.bad(lambda d: d["suites"][key]["terminals"].update({"80": "D3PASS 0"}))
        self.bad(lambda d: d["suites"]["run"]["terminals"].update(
            {"80": "=== simulate exit=None wall=1.000 s"}))
        with self.assertRaises(ValueError):
            terminator("=== simulate exit=None wall=1801.000 s\nD3PASS 11671",
                       {"verdict": "open", "reason": "simulation error None", "index": 80})

    def test_anchors(self):
        _, _, rows, _, anchors = self.runs[0]
        changed = copy.deepcopy(anchors)
        idx, addr, value = changed["literal_reads"][3]
        changed["literal_reads"][3] = idx, addr, value ^ 1
        with self.assertRaises(ValueError):
            anchors_ok(rows, changed)
        changed = copy.deepcopy(anchors)
        key = "D3Y/levels-irqwait-auto"
        number, _, value = changed["captured"][key]
        changed["captured"][key] = number, 0, value
        with self.assertRaises(ValueError):
            anchors_ok(rows, changed)

    def test_pin_operations(self):
        rows = self.runs[0][2]
        events = pin_expectations(rows)
        self.assertEqual(len(events), 20)
        clk = min(events)
        for i, bit in ((clk-1, 81), (clk, 17), (clk, 9)):
            changed = list(rows)
            changed[i] = Row(rows[i].case, rows[i].packed ^ (1 << bit))
            with self.assertRaises(ValueError):
                pin_expectations(changed)

    def test_no_credit_on_ambiguous_log(self):
        for text in ("no result", "D3PASS 9\nD3MISS 3 read 00000000 00000001"):
            with self.assertRaises(ValueError):
                terminator(text, {"index": 0, "verdict": "clean"})


if __name__ == "__main__":
    unittest.main()
