"""The queue sizing trial must start on the very route whose pin lookup failed."""
import json
from pathlib import Path
import unittest

from measure import KEYS
from prepare import TRIALS


class QueueRoute(unittest.TestCase):
    def test_repair_inputs_and_remaining_failure(self):
        folder = Path(__file__).resolve().parent / "failed"
        before = json.loads((folder / "queue-40.json").read_text())
        new = json.loads((folder / "queuemargin-preview-40.json").read_text())
        trial = TRIALS["queue"]["timing"]["margin"]
        self.assertEqual(new["staged_tree"], trial["staged_tree"])
        self.assertEqual(new["src"], trial["source"])
        self.assertEqual(new["scope"], "diagnostic_only")
        first = before["diagnostic"]
        self.assertEqual(first["before_fill_sha256"], new["before_fill_sha256"])
        self.assertEqual(first["original_before_repair_sha256"], new["before_repair_sha256"])
        self.assertEqual(new["probe_matches"], {key: before[key] for key in KEYS})
        self.assertEqual(new["added_buffers"], 19)
        self.assertEqual(new["resized_cells"], 20)
        self.assertEqual(new["delay_cells"], 0)
        self.assertEqual(new["checks"]["supply_stripes"], 22)
        for key in ("drc", "grid", "slew", "cap", "fanout", "hold_fail", "antenna", "open"):
            self.assertEqual(new[key], 0)
        self.assertEqual(new["setup_fail"], 1)
        self.assertGreater(new["hold_ns"], 0)
        self.assertLess(new["setup_ns"], 0)
        self.assertNotIn("gds_sha256", new)


if __name__ == "__main__":
    unittest.main()
