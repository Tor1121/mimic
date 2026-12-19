"""The ordinary held-out logs omit the five long infrared tests."""
import tempfile
import unittest
from pathlib import Path
import shutil

from compare_replay import check_rounds
from prepare import REPO


class RoundCoverage(unittest.TestCase):
    def test_control_must_also_include_full_clock(self):
        logs = REPO / "verif/replay"
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            shutil.copyfile(logs / "heldout-2026-12-13.tsv", directory / "heldout.tsv")
            shutil.copyfile(logs / "heldout3-2026-12-14.tsv", directory / "heldout3.tsv")
            with self.assertRaisesRegex(ValueError, "test_at_40_mhz"):
                check_rounds(directory)


if __name__ == "__main__":
    unittest.main()
