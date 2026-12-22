"""Controls for the release monitor and completion of a timed run."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import audit
import reset_check


class Release(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def trace(self, release, extra=""):
        path = self.path / "release.txt"
        path.write_text("assert 0 0 11111111 00010000\n"
                        "sample 1000 0 11111111 00010000\n"
                        "event 1700 0 11111110 00000000\n"
                        "event 2000 0 10000000 00000000\n"
                        f"event {release} 0 00000000 00000000\n"
                        f"{extra}"
                        "sample 100000 0 00000000 00000000\n")
        return path

    def test_last_bit_and_period_boundary(self):
        times, low = reset_check.release_times(reset_check.read_trace(self.trace(20833)))
        self.assertEqual(times, [1700] + [2000]*6 + [20833])
        self.assertEqual(low, 1700)
        self.assertTrue(reset_check.score(self.path)[0])
        self.trace(20834)
        self.assertFalse(reset_check.score(self.path)[0])

    def test_pin_reenabled_after_release(self):
        self.trace(3100, "event 45000 0 00000010 00000000\n")
        with self.assertRaisesRegex(ValueError, "reasserted"):
            reset_check.score(self.path)

    def test_dedicated_outputs_must_stay_low(self):
        self.trace(3100, "event 45000 0 00000000 00000001\n")
        self.assertFalse(reset_check.score(self.path)[0])

    def test_unknown_and_truncated_observations(self):
        self.trace(3100, "event 45000 0 0000000x 00000000\n")
        with self.assertRaisesRegex(ValueError, "unknown"):
            reset_check.score(self.path)
        path = self.trace(3100)
        path.write_text(path.read_text().split("sample 100000")[0])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            reset_check.score(self.path)

    def test_continuation_keeps_prior_failures_and_requires_every_case(self):
        old = self.path / "old"
        old.mkdir()
        cases = ["test.reset_held_releases_the_pads", "test.first", "test.second"]
        with patch.object(audit, "CASES", cases), patch.object(audit, "annotate", return_value="ok"), \
                patch.object(audit.filecmp, "cmp", return_value=True), patch.object(audit, "pin_run") as run:
            run.side_effect = [(cases[:2], {cases[0]}), (cases[::2], set())]
            ok, details = audit.timed(self.path, "slow", old)
            self.assertFalse(ok)
            self.assertIn("2/3 passed, 0 unrun", details)
            run.side_effect = [(cases[:2], set()), (cases[:1], set())]
            with self.assertRaisesRegex(ValueError, "incomplete continuation"):
                audit.timed(self.path, "slow", old)
