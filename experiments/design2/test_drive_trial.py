"""Check the incremental buffer experiment against its paired placement."""
import json
import unittest

import test_timing_trials as repairs


class ExtraBuffers(unittest.TestCase):
    def test_five_extra_drivers_on_the_same_wires(self):
        repairs.Reroutes().check_crc("drive", 40)
        def record(name):
            return json.loads((repairs.HERE / f"failed/crc-{name}-40.json").read_text())
        first, follow = record("pins"), record("drive")
        for field in ("before_fill_sha256", "resized_cells", "delay_cells"):
            self.assertEqual(first[field], follow[field])
        self.assertEqual(follow["added_buffers"] - first["added_buffers"], 5)
        self.assertEqual(follow["cells"] - first["cells"], 5)
        self.assertLess(follow["setup_ns"], 0)
