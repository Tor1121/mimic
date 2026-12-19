"""Keep the clock selection regression in the complete replay."""
from collections import Counter
import unittest

from compare_replay import all_additions, compare


class ClockSelection(unittest.TestCase):
    def test_complete_ethernet_replay_includes_both_buses(self):
        required = all_additions("rxfast")
        previous = Counter((f"tests/test_{module}.py::receive", 1, 21)
                           for module in ("mrx_track", "mrx48"))
        with self.assertRaisesRegex(ValueError, "mrx_select"):
            compare(Counter(), previous, required)
        rows = previous.copy()
        for spi in (True, False):
            rows[f"tests/test_mrx_select.py::mode[{spi}]", 1, 6] += 1
        self.assertEqual(compare(Counter(), rows, required)["cases"], 4)
