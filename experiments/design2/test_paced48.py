"""Associate the new sender with the models, real machine and routed netlists."""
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


P = Path(__file__).resolve().parent / "paced48"


def record(name):
    return json.loads((P / (name + ".json")).read_bytes())


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


class SenderTests(unittest.TestCase):
    def test_frames(self):
        data = record("results")
        self.assertEqual(git(REPO, "rev-parse", data["base"] + "^{tree}"), data["frozen"]["tree"])
        self.assertEqual(tested_tree(data["base"]), data["combined"]["tree"])
        self.assertEqual(data["combined"]["binary_sha256"],
                         read("concurrent")["trials"]["combined"]["binary_sha256"])
        for key in ("frozen", "combined"):
            self.assertEqual(git(REPO, "rev-parse", data[key]["tree"] + ":src"), data[key]["source"])
        for key, count, devices in (("send", 15, 15), ("both", 17, 17), ("phase", 2, 24 + 48),
                                     ("lengths", 1515, 1515)):
            self.assertEqual(data[key]["cases"], count)
            self.assertEqual(data[key]["chips"], devices)
            self.assertGreater(data[key]["clocks"], devices * 3000)
        self.assertGreater(data["lengths"]["clocks"], 45_000_000)
        for path, value in data["files"].items():
            self.assertEqual(digest(P / path), value)
        self.assertEqual(digest(P.parent / "ethernet48/line48.py"), data["peer_sha256"])

    def test_proof_rebuilds_the_driver_image(self):
        proof = record("proof")
        for path, expected in proof["files"].items():
            self.assertEqual(digest(P / "formal" / path), expected)
        self.assertEqual(digest(REPO / "src/mimic_sm.v"), proof["sm_sha256"])
        expected = {"cadence": "proved", "drift": 27, "polarity": 28, "finish": [127, 132]}
        self.assertEqual(proof["both"], expected)
        with TemporaryDirectory() as tmp:
            paths = os.pathsep.join(map(str, (REPO / "sw", P)))
            subprocess.run([sys.executable, str(P / "formal/image.py")], check=True,
                           cwd=tmp, env=dict(os.environ, PYTHONPATH=paths))
            self.assertEqual(digest(Path(tmp) / "image.vh"), proof["image_sha256"])

    def test_first_echo(self):
        echo = record("link")
        self.assertEqual(echo["chip"], record("results")["combined"])
        for name, h in echo["files"].items():
            if name == "tap_ping.py":
                data = subprocess.check_output(
                    ["git", "show", record("results")["base"] + ":verif/linux/tap_ping.py"], cwd=REPO)
                self.assertEqual(hashlib.sha256(data).hexdigest(), h)
            else:
                folder = P.parent / "ethernet48" if name == "line48.py" else P
                self.assertEqual(digest(folder / name), h)
        self.assertEqual(echo["replay"]["cases"], 1)
        self.assertEqual(echo["replay"]["clocks"], 719000)

    def test_memory_supply(self):
        proof = record("service")
        self.assertEqual(digest(REPO / "src/mimic_store.v"), proof["store_sha256"])
        for path, expected in proof["files"].items():
            self.assertEqual(digest(P / "formal" / path), expected)
        checks = proof["both"]
        self.assertEqual(checks["supply"], "proved")
        for key in ("load", "flood"):
            self.assertEqual(checks[key]["stream_words"], 263)
            self.assertEqual(checks[key]["slot"], 16)
            self.assertEqual(checks[key]["delivered"], key == "load")
        self.assertEqual(checks["load"]["arrivals"], 3)
        self.assertEqual(checks["flood"]["arrivals"], 16)
        self.assertEqual(checks["overlap"]["tx_start"], 760)
        self.assertEqual(checks["overlap"]["stream_words"], 264)

    def test_maximum_ping_reached_each_layout(self):
        info = record("pins")
        for name, expected in info["files"].items():
            folder = P.parent / "ethernet48" if name == "line48.py" else P
            self.assertEqual(digest(folder / name), expected)
        self.assertEqual(info["period_ps"], 20834)
        rtl, *gates = info["tests"]
        self.assertEqual(rtl["tree"], read("recent")["routing_tree"])
        self.assertEqual([gate["request"] for gate in gates], [40, 47, 48])
        for row in gates:
            layout = P.parent / "results" / f"routed-{row['request']}.json"
            self.assertEqual(row["nl_sha256"], json.loads(layout.read_bytes())["nl_sha256"])
            self.assertEqual(row["end_ps"], rtl["end_ps"])


if __name__ == "__main__":
    unittest.main()
