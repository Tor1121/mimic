# SPDX-License-Identifier: Apache-2.0
"""Negative controls for decisions that do not require an HDL tool."""
from pathlib import Path
import tempfile
import unittest

import campaign
from inventory import snapshot, TOTALS
from vectors import Row, generate


class Verdicts(unittest.TestCase):
    def setUp(self):
        self.rows = [Row("reset", 0), Row("input", 1 << 122 | 1 << 120 | 0x7a << 33)]
        self.fatal = "FATAL: /work/compare.sv:28: D3MISS 1 read 0000007a 0000007b\n"

    def test_simulation(self):
        result = campaign.simulation(1, self.fatal, self.rows)
        self.assertEqual(result["verdict"], "caught")
        self.assertEqual(result["case"], "input")
        self.assertEqual(result["cycle"], 1)
        for rc in (0, None, -9, 2):
            self.assertEqual(campaign.simulation(rc, self.fatal, self.rows)["verdict"], "open")
        self.assertEqual(campaign.simulation(0, "D3PASS 2\n", self.rows)["reason"], "no difference")

    def test_incomplete(self):
        for message in (self.fatal * 2, "Tool timed out", "D3PASS 1", "vvp abort",
                        self.fatal.replace("D3MISS", "D3UNKNOWN"),
                        self.fatal.replace("7b", "7x"), self.fatal.replace("compare.sv", "foreign.sv"),
                        self.fatal + "D3PASS 2\n", self.fatal + "ERROR: unrelated\n"):
            self.assertEqual(campaign.simulation(1, message, self.rows)["verdict"], "open")
        for message in (self.fatal.replace("1 read", "2 read"),
                        self.fatal.replace("1 read", "0 read"),
                        self.fatal.replace("7a", "7b"), self.fatal.replace("7a", "7c")):
            with self.assertRaises(ValueError):
                campaign.simulation(1, message, self.rows)

    def test_tool_errors(self):
        for stage in ("loops", "process-sm", "compile"):
            for text in ("command not found", "timeout", "ERROR: crashed", "syntax error", ""):
                self.assertIsNone(campaign.diagnostics(stage, text))
        self.assertIsNotNone(campaign.diagnostics("process-sm", "ERROR: Async reset failed"))
        self.assertIsNone(campaign.diagnostics("compile", "ERROR: Async reset failed"))
        self.assertIsNotNone(campaign.diagnostics("loops", "x: error: unroll limit reached"))
        self.assertIsNone(campaign.diagnostics("loops", "x: warning: unroll limit reached"))


class Census(unittest.TestCase):
    def test_census_and_vectors(self):
        with snapshot() as (root, gen, edits):
            self.assertEqual(sum(lines for lines, edits in TOTALS.values()), 157)
            self.assertEqual(len(edits), 227)  # includes clean control
            self.assertEqual([e.index for e in edits if gen.loop_edit(e.token)], [28, 29, 212, 213])
            for edit in edits:
                with tempfile.TemporaryDirectory() as td:
                    src = edit.plant(gen, td)
                    changed = {p.name for p in (root / "src").iterdir() if p.is_file() and
                               p.read_bytes() != (src / p.name).read_bytes()}
                    self.assertEqual(changed, {edit.name} if edit.index else set())
            rows, digest = generate(root, Path(root) / "vectors.hex")
            self.assertEqual(len(rows), 2191)
            self.assertEqual(digest, "14d75e083742654398cd0244f4e3cb16889e6e59afe77400a51ba421196ca647")
            self.assertTrue({"direct", "overlay", "repeat-fixed", "repeat-round", "sparse"}
                            <= {r.case for r in rows})


if __name__ == "__main__":
    unittest.main()
