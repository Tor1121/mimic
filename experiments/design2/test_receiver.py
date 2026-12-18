"""Tracking adds tests and keeps the first receiver's checks unchanged."""
from collections import Counter
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from compare_replay import additions, compare
from prepare import BASE, REPO, check_changes, feature_patch, git


class Receiver(unittest.TestCase):
    def test_keeps_both_windows(self):
        # Test and proof blobs from the first version in 0d66573.
        previous = {
            "sw/tests/test_mrx48.py": "3f9b4853f997e7159234f5455def03baea9daafd",
            "test/mrx48_pins.py": "b3bfaac686b991709df7bcb6b5838b2996a24f84",
            "verif/formal/mrx48.sby": "a43196773572b766354d8a8676ef2b508049f49c",
            "verif/formal/mrx48_props.v": "55a4e3f93224648e094043fb3e04ab1f53779c40",
            "verif/lockstep/mrx48.py": "da14a09ed68d72775010d64e8b878efbae09822d",
        }
        with tempfile.TemporaryDirectory() as folder:
            with patch.dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "index")):
                git(REPO, "read-tree", BASE)
                git(REPO, "apply", "--cached", "--whitespace=error", feature_patch("rxfast"))
                check_changes(REPO, "rxfast")
                for file, blob in previous.items():
                    self.assertEqual(git(REPO, "rev-parse", ":" + file), blob)

    def test_each_set_of_extra_replays_is_required(self):
        required = additions("rxfast")
        rows = Counter((f"tests/test_{module}.py::frame", 1, 500)
                       for module in ["mrx48", "mrx_track"])
        self.assertEqual(compare(Counter(), rows, required)["clocks"], 1000)
        for row in rows:
            with self.assertRaisesRegex(ValueError, "No tests"):
                compare(Counter(), Counter([row]), required)
