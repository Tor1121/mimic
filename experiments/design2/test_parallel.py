"""Check the files and measured results of the parallel UART transmitter."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from prepare import REPO, git
from test_recent import read, tested_tree


P = Path(__file__).resolve().parent / "parallel"


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def record():
    return json.loads((P / "results.json").read_bytes())


class ParallelTests(unittest.TestCase):
    def test_software(self):
        data = record()
        for filename, expected in data["files"].items():
            self.assertEqual(digest(P / filename), expected)
        chips = data["circuits"]
        self.assertEqual(chips["frozen"]["tree"], git(REPO, "rev-parse", data["base"] + "^{tree}"))
        self.assertEqual(chips["combined"]["tree"], tested_tree(data["base"]))
        self.assertEqual(chips["combined"]["binary_sha256"],
                         read("concurrent")["trials"]["combined"]["binary_sha256"])
        for name, item in chips.items():
            self.assertEqual(item["source"], git(REPO, "rev-parse", item["tree"] + ":src"))
            for path, key in [("mimic_sm.v", data["proof"]["sm_sha256"]),
                              ("mimic_regs.vh", data["proof"]["regs_sha256"][name])]:
                text = subprocess.check_output(["git", "show", item["source"] + ":" + path], cwd=REPO)
                self.assertEqual(hashlib.sha256(text).hexdigest(), key)
        for key, n, clocks in [("check", 14, 216147), ("five", 5, 42934)]:
            row = data[key]
            self.assertEqual((row["cases"], row["chips"], row["clocks"]), (n, n, clocks))

    def test_configuration_and_proof(self):
        proof = record()["proof"]
        for name, expected in proof["files"].items():
            self.assertEqual(digest(P / "formal" / name), expected)
        with TemporaryDirectory() as tmp:
            paths = os.pathsep.join(map(str, (P, REPO / "sw")))
            env = dict(os.environ, PYTHONPATH=paths)
            subprocess.run([sys.executable, P / "formal/image.py"], check=True, cwd=tmp, env=env)
            self.assertEqual(digest(Path(tmp) / "program.vh"), proof["image_sha256"])
            subprocess.run([sys.executable, "-c", """
from lanes import program, config, PADS, group
prog = program()
fixed = vars(config(prog, PADS, 4))
for i, first in enumerate(PADS):
    for n in range(1, 16-i):
        pins = group(first, n)
        width = pins[-1] - first + 1
        for clocks in [4, 5, 6, 7, 417, 4*65535]:
            trial = vars(config(prog, pins, clocks))
            if trial != dict(fixed, pinctrl=(width << 20) | first, clkdiv=clocks << 14):
                raise ValueError((pins, clocks))
"""], check=True, cwd=tmp, env=env)
        jobs = proof["both"]
        self.assertEqual(jobs["always"], "induction")
        steps = [jobs["early"], jobs["shift"], *jobs["examples"]]
        self.assertEqual([k["step"] for k in steps], [5, 14, 10, 78])
        lines = (P / "formal/lanes.v").read_text().splitlines()
        for point, expr in zip(steps, ["assert(x == (ready", "assert(values == expected)",
                                       "cover(act", "cover(send"]):
            self.assertIn(expr, lines[point["line"] - 1])

    def test_pins(self):
        data = record()
        self.assertEqual(data["period_ps"], 20834)
        rtl, *gates = data["pins"]
        self.assertEqual(rtl["tree"], read("recent")["routing_tree"])
        self.assertEqual([r["request"] for r in gates], [40, 47, 48])
        for row in gates:
            path = P.parent / "results" / f"routed-{row['request']}.json"
            self.assertEqual(row["nl_sha256"], json.loads(path.read_bytes())["nl_sha256"])
            self.assertEqual(row["end_ps"], rtl["end_ps"])
        self.assertGreater(rtl["end_ps"], 500_000_000)


if __name__ == "__main__":
    unittest.main()
