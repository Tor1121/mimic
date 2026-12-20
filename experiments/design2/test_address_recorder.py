"""Tie the address recorder to the routed design and the original machine."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from prepare import REPO
from test_parallel import digest, record as parallel


P = Path(__file__).resolve().parent / "addresses"


def record():
    return json.loads((P / "results.json").read_bytes())


class AddressRecorderTests(unittest.TestCase):
    def test_program_and_clocks(self):
        result = record()
        self.assertEqual(result["circuits"], parallel()["circuits"])
        self.assertEqual(result["base"], parallel()["base"])
        for filename, h in result["files"].items():
            self.assertEqual(digest(P / filename), h)
        for name, n, clocks in [("both", 15, 676760), ("combined", 12, 577294)]:
            row = result[name]
            self.assertEqual((row["cases"], row["chips"], row["clocks"]), (n, n, clocks))

    def test_machine_checks(self):
        proof = record()["proof"]
        for key in ("regs_sha256", "sm_sha256"):
            self.assertEqual(proof[key], parallel()["proof"][key])
        for filename, h in proof["files"].items():
            self.assertEqual(digest(P / "formal" / filename), h)
        with TemporaryDirectory() as tmp:
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (P, REPO / "sw"))))
            subprocess.run([sys.executable, P / "formal/image.py"], cwd=tmp, check=True, env=env)
            self.assertEqual(digest(Path(tmp) / "program.vh"), proof["image_sha256"])
        jobs = proof["both"]
        self.assertEqual(jobs["always"], "induction")
        cases = [jobs["wide"], jobs["early"], *jobs["examples"]]
        self.assertEqual([c["step"] for c in cases], [5, 512, 644, 1156])
        lines = (P / "formal/capture.v").read_text().splitlines()
        tests = ["assert(isr == bits", "assert(y ==", "count == 80", "count == 144"]
        for case, text in zip(cases, tests, strict=True):
            self.assertIn(text, lines[case["line"] - 1])

    def test_pins(self):
        result = record()
        self.assertEqual(result["period_ps"], 20834)
        for row, ref in zip(result["pins"], parallel()["pins"], strict=True):
            self.assertEqual(dict(row, end_ps=ref["end_ps"]), ref)
            self.assertEqual(row["end_ps"], result["pins"][0]["end_ps"])
            self.assertGreater(row["end_ps"], 3_000_000_000)


if __name__ == "__main__":
    unittest.main()
