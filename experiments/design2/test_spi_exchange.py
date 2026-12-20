"""Check the SPI burst, its pause search, the machine model and the pin tests."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from prepare import REPO
from test_parallel import digest, record as parallel


P = Path(__file__).resolve().parent / "spi_exchange"


def record():
    return json.loads((P / "results.json").read_bytes())


class ExchangeTests(unittest.TestCase):
    def test_load_and_replay(self):
        data = record()
        same = parallel()
        self.assertEqual(data["base"], same["base"])
        self.assertEqual(data["circuits"], same["circuits"])
        for name, expected in data["files"].items():
            self.assertEqual(digest(P / name), expected)
        for key, n, clocks in [("first", 14, 613939), ("revised", 14, 608931),
                               ("final", 14, 608931), ("edges", 11, 836144)]:
            row = data[key]
            self.assertEqual((row["cases"], row["chips"], row["clocks"]), (n, n, clocks))
        self.assertEqual(data["final"], data["revised"])

    def test_one_step(self):
        proof = record()["proof"]
        for key in ("sm_sha256", "regs_sha256"):
            self.assertEqual(proof[key], parallel()["proof"][key])
        for name, expected in proof["files"].items():
            self.assertEqual(digest(P / "formal" / name), expected)
        with TemporaryDirectory() as tmp:
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (P, REPO / "sw"))))
            subprocess.run([sys.executable, P / "formal/image.py"], check=True, cwd=tmp, env=env)
            self.assertEqual(digest(Path(tmp) / "program.vh"), proof["image_sha256"])
            self.assertEqual(digest(Path(tmp) / "steps.vh"), proof["steps_sha256"])
        jobs = proof["both"]
        self.assertEqual(jobs["transfer"], "pass")
        lines = (P / "formal/burst.v").read_text().splitlines()
        for kind, expr in [("bit", "assert(pins == (osr[31]"), ("refill", "assert(take == pop")]:
            self.assertEqual(jobs[kind]["step"], 1)
            self.assertIn(expr, lines[jobs[kind]["line"] - 1])

    def test_pauses(self):
        timing = record()["timing"]
        self.assertEqual(timing, json.loads(subprocess.check_output([sys.executable, P / "timing.py"])))
        self.assertEqual(timing["complete"], dict(half=8, lead=3, select=12, states=6276,
                                                  releases=6595, earliest=2, latest=28))
        self.assertEqual([(r["half"], r["lead"], r["rises"]) for r in timing["missed"]],
                         [(8, 4, 1), (7, 3, 1), (6, 2, 1)])

    def test_pins(self):
        data = record()
        self.assertEqual(data["period_ps"], 20834)
        self.assertEqual([r.get("request") for r in data["pins"]], [None, 40, 47, 48])
        for row, ref in zip(data["pins"], parallel()["pins"], strict=True):
            self.assertEqual(dict(row, end_ps=ref["end_ps"]), ref)
            self.assertEqual(row["end_ps"], data["pins"][0]["end_ps"])
            self.assertGreater(row["end_ps"], 500_000_000)


if __name__ == "__main__":
    unittest.main()
