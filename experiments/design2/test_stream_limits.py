"""Keep the queue and memory bounds tied to the exact controller and receive program."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from prepare import HERE, REPO, git
from test_recent import tested_tree


FOLDER = HERE / "arrivals/stream"


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = json.loads((FOLDER / "results.json").read_bytes())

    def test_same_program_on_the_two_designs(self):
        base = self.result["base"]
        for version, tree in [("frozen", base), ("combined", tested_tree(base))]:
            with self.subTest(version=version):
                description = self.result[version]
                self.assertEqual(description["src"], git(REPO, "rev-parse", tree + ":src"))
                files = dict(self.result["shared"])
                files["src/mimic_regs.vh"] = description["registers"]
                for path, expected in files.items():
                    data = subprocess.check_output(["git", "show", tree + ":" + path], cwd=REPO)
                    self.assertEqual(digest(data), expected)

    def test_rebuild_the_image(self):
        for path, expected in self.result["files"].items():
            self.assertEqual(digest((FOLDER / path).read_bytes()), expected)
        with TemporaryDirectory() as tmp:
            env = dict(os.environ, PYTHONPATH=str(REPO / "sw"))
            subprocess.run([sys.executable, str(FOLDER / "image.py")], cwd=tmp, env=env, check=True)
            self.assertEqual(digest((Path(tmp) / "image.vh").read_bytes()), self.result["image"])

    def test_worst_cases_and_counterexamples(self):
        proof = self.result["checks"]
        self.assertEqual(proof["controller"], "proved")
        self.assertEqual(proof["program"], "proved")
        self.assertEqual(proof["push_pc"], [14, 17, 19])
        self.assertEqual(proof["polling"], "proved")
        self.assertEqual(proof["quiet"], dict(occupied=2, head_taken_by=3, delivered_by=5))
        self.assertEqual(proof["sparse"], dict(occupied=3, head_taken_by=5, delivered_by=6))
        for field in ("waits", "peak"):
            self.assertEqual(len(proof[field]), 3)
        for task, depth in [("busy", 40), ("short", 132), ("tail", 132), ("waits", 40), ("peak", 40)]:
            self.assertTrue(proof[task] and all(0 < step < depth for step in proof[task]))


if __name__ == "__main__":
    unittest.main()
