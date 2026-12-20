"""Match the two-line reader and its proofs to the actual chips exercised."""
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


L = Path(__file__).resolve().parent
P = L / "line_crc"


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def record():
    return json.loads((P / "results.json").read_bytes())


def run(folder, script, *args):
    paths = os.pathsep.join(map(str, (P, REPO / "sw")))
    return subprocess.check_output([sys.executable, script, *args], text=True, cwd=folder,
                                   env=dict(os.environ, PYTHONPATH=paths))


class LineTests(unittest.TestCase):
    def test_programs_and_recordings(self):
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
            for filename, key in [("mimic_sm.v", data["proof"]["sm_sha256"]),
                                  ("mimic_regs.vh", data["proof"]["regs_sha256"][name])]:
                text = subprocess.check_output(["git", "show", item["source"] + ":" + filename], cwd=REPO)
                self.assertEqual(hashlib.sha256(text).hexdigest(), key)
        for key, n, sims, clocks in [("first", 8, 8, 1162369), ("positions", 3, 7, 849666)]:
            row = data[key]
            self.assertEqual((row["cases"], row["chips"], row["clocks"]), (n, sims, clocks))
        self.assertEqual(run(P, P / "disjoint.py").strip(), "131072 steps, check value 0x4b37")

    def test_proof_inputs(self):
        proof = record()["proof"]
        for filename, stamp in proof["files"].items():
            self.assertEqual(digest(P / "formal" / filename), stamp)
        with TemporaryDirectory() as tmp:
            run(tmp, P / "formal/image.py")
            self.assertEqual(digest(Path(tmp) / "line.vh"), proof["image_sha256"])
            run(tmp, "-c", """
from twolines import programs, settings
for name, program in programs().items():
    capture = name == 'second_bytes'
    initial = vars(settings(program, 5, 1, capture=capture))
    for pin in range(16):
        for div in [1, 417/32, 65535]:
            expected = dict(initial, execctrl=(initial['execctrl'] & 0xe0ffffff) | pin << 24,
                            pinctrl=(initial['pinctrl'] & 0xfff07fff) | pin << 15,
                            clkdiv=int(div * 256) << 8)
            if vars(settings(program, pin, div, capture=capture)) != expected:
                raise ValueError((name, pin, div))
""")

    def test_induction_controls_and_examples(self):
        result = record()["proof"]["both"]
        self.assertEqual(result["stream"], "induction")
        self.assertEqual(result["divider"], {job: "pass" for job in ("crc0", "crc1", "crc2", "crc3", "bytes")})
        lines = (P / "formal/two.v").read_text().splitlines()
        checks = [result["tap"], result["skew"], *result["examples"]]
        self.assertEqual([row["step"] for row in checks], [72, 54, 281, 1338, 1658])
        for row, fragment in zip(checks, ["assert(ao == remainder)", "assert(b == 7 && db == 2-count",
                                          "cover(take", "av != 0", "av == 0"]):
            self.assertIn(fragment, lines[row["line"] - 1])

    def test_spi_on_the_routed_chips(self):
        data = record()
        self.assertEqual(data["period_ps"], 20834)
        rtl, *gates = data["pins"]
        self.assertEqual(rtl["tree"], read("recent")["routing_tree"])
        self.assertGreater(rtl["end_ps"], 4_000_000_000)
        self.assertEqual([r["request"] for r in gates], [40, 47, 48])
        for row in gates:
            path = L / "results" / f"routed-{row['request']}.json"
            self.assertEqual(row["nl_sha256"], json.loads(path.read_bytes())["nl_sha256"])
            self.assertEqual(row["end_ps"], rtl["end_ps"])


if __name__ == "__main__":
    unittest.main()
