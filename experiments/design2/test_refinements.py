"""Verify both later RTL revisions against the original regression records."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from prepare import BASE, EXTENSION, HERE, OPTIONS, REPO, REVISION, git, stage


def read(path):
    return json.loads(path.read_text())


class RefinedTrials(unittest.TestCase):
    def test_regressions_and_old_stimuli(self):
        software = read(HERE / "software.json")
        rounds = read(HERE / "heldout.json")
        checks = read(HERE / "checks.json")["crc"]
        simulators = {trial["binary_sha256"] for trial in rounds["trials"].values()}
        for name, folder, counts, locks in (("crcseed", REVISION, (60, 60, 24649), 1),
                                             ("rxfast", EXTENSION, (28, 61, 570380), 2)):
            with self.subTest(name=name):
                item = read(folder / "checks.json")
                self.assertEqual(item["src"], OPTIONS[name]["source"])
                self.assertEqual(item["replay"]["existing"], software["existing"])
                new = item["replay"]["new"]
                self.assertEqual(tuple(new[k] for k in ("cases", "chips", "clocks")), counts)
                self.assertEqual(item["heldout"]["heldout"], rounds["existing"]["rounds_1_2"])
                self.assertEqual(item["heldout"]["heldout3"], rounds["existing"]["round_3"])
                binary = item["frozen_suite"]["binary_sha256"]
                self.assertRegex(binary, r"^[0-9a-f]{64}$")
                self.assertNotIn(binary, simulators)
                simulators.add(binary)
                if name == "rxfast":
                    self.assertEqual(binary, read(HERE / "ethernet48/checks.json")["binary_sha256"])
                for label, expected in (("frozen_suite", software["trials"]["crc"]["frozen_model"]),
                                        ("frozen_heldout", rounds["trials"]["crc"])):
                    self.assertEqual(item[label], dict(expected, binary_sha256=binary))
                self.assertEqual(len(set(item["feature_pins"])), locks)
                self.assertTrue(item["feature_pins"][0].startswith(OPTIONS[name]["pins"] + "."))
                for key, ref in checks.items():
                    if key.startswith("lockstep_"):
                        self.assertEqual(item[key], dict(ref, new=locks))
                    elif key not in ("src", "feature_pins", "layout_tools", "legacy_proof"):
                        self.assertEqual(item[key], ref)
                self.assertEqual(item["layout_tools"], 29 if name == "crcseed" else 24)
                self.assertEqual(item["formal_tasks"], {"pass": 46, "expected_counterexamples": 3})
                extra, fixed = (240, 7) if name == "crcseed" else (5, 5)
                self.assertEqual(item["legacy_proof"], dict(shared=5380, added=extra,
                                                           at_reset=fixed, zero=True, one=True))

    def test_crc_equivalence(self):
        self.assertEqual(read(REVISION / "checks.json")["crc_equivalence"],
                         dict(state_bits=236, zero=True, one=True))

    def test_receiver_proof_on_the_actual_trial(self):
        proof = read(EXTENSION / "checks.json")["receiver_proof"]
        self.assertEqual((proof["proven"], proof["covered"]), (2, 2))
        files = proof["files_sha256"]
        self.assertEqual(set(files), {"src/mimic_mrx.v"} | {
            "verif/formal/" + unit + suffix for unit in ("mrx48", "mrx_track")
            for suffix in (".sby", "_props.v")})
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
                git(REPO, "read-tree", BASE)
                stage(REPO, "rxfast")
                for file, expected in files.items():
                    data = subprocess.check_output(["git", "show", ":" + file], cwd=REPO)
                    self.assertEqual(hashlib.sha256(data).hexdigest(), expected)
