"""Fail early if a trial prevents a standing proof from planting a fault."""
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from prepare import BASE, OPTIONS, REPO, git, stage


class FaultSites(unittest.TestCase):
    def test_unit_proofs_can_still_plant_each_fault(self):
        faults = runpy.run_path(REPO / "verif/formal/mutate_units.py")["FAULTS"]
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
                for trial in OPTIONS:
                    git(REPO, "read-tree", BASE)
                    stage(REPO, trial)
                    for unit, edits in faults.items():
                        rtl = git(REPO, "show", f":src/mimic_{unit}.v")
                        for name, old, _ in edits:
                            with self.subTest(trial=trial, unit=unit, fault=name):
                                self.assertEqual(rtl.count(old), 1)
