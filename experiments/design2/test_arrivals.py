"""Bind the rate proof to the combined receiver and exercise both tight examples."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from prepare import HERE, REPO, git
import routed
from test_recent import tested_tree


CHECK = HERE / "arrivals"


class ReceiverRate(unittest.TestCase):
    def test_proof_uses_the_routed_receiver(self):
        record = json.loads((CHECK / "results.json").read_text())
        self.assertEqual(record["src"], routed.SPEC["source"])
        for name, digest in record["checks"].items():
            self.assertEqual(hashlib.sha256((CHECK / name).read_bytes()).hexdigest(), digest)
        self.assertEqual(record["proof"], "proved")
        self.assertEqual(record["tight"]["peak"], 101)
        self.assertGreater(record["nominal"]["peak"], 101)
        for key in ("tight", "nominal"):
            self.assertTrue(0 < record[key]["step"] < 256)

    def test_repeat_the_model_and_rtl_examples(self):
        data = json.loads((CHECK / "results.json").read_text())
        tree = tested_tree(data["base"])
        self.assertEqual(git(REPO, "rev-parse", tree + ":src"), data["src"])
        with TemporaryDirectory() as directory:
            path = Path(directory)
            for name, digest in data["design"].items():
                target = path / name
                target.parent.mkdir(exist_ok=True, parents=True)
                raw = subprocess.check_output(["git", "show", f"{tree}:{name}"], cwd=REPO)
                self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
                target.write_bytes(raw)
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (path / "sw", HERE / "combined"))))
            text = subprocess.check_output([sys.executable, str(CHECK / "bound.py")],
                                           cwd=path, env=env, text=True)
            self.assertIn("Maximum balance 101, 3 bits in 4 clocks", text)
            self.assertIn("PASS 235 clocks, 10 reads per 47 clocks", text)


if __name__ == "__main__":
    unittest.main()
