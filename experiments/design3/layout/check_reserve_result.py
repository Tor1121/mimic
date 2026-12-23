# SPDX-License-Identifier: Apache-2.0
"""Do not assume that endpoints missing from the printed list got faster."""
from copy import deepcopy
import unittest

from reserve_result import changes, endpoint

INITIAL = {
    "slow/D": (.2, "ff"),
    "gate/GATE": (.22, "gate"),
    "before/D": (.25, "ff"),
    "edge/D": (.3, "ff"),
    "still/D": (.36, "ff"),
}
FINAL = {
    "gate/GATE": (.44, "gate"),
    "slow/D": (.48, "ff"),
    "after/D": (.45, "ff"),
    "edge/D": (.3, "ff"),
    "still/D": (.34, "ff"),
}
SELECTION = {"slow/D": "long", "gate/GATE": "medium", "before/D": "short", "hidden/D": "short"}


class Cases(unittest.TestCase):
    def test_select_worst(self):
        for use in (FINAL, dict(reversed(list(FINAL.items())))):
            self.assertEqual(endpoint(use, SELECTION),
                             dict(pin="edge/D", cell="ff", slack_ns=.3, inserted=None))

    def test_rounding_and_regression(self):
        result = changes(INITIAL, FINAL, SELECTION)
        self.assertEqual(result["before"]["inserted"], "long")
        self.assertEqual(result["groups"]["long"]["min_delta_ns"], .28)
        self.assertEqual(result["groups"]["medium"]["improved"], 1)
        free = result["groups"]["unchanged"]
        self.assertEqual(free["paired"], 2)
        self.assertEqual(free["improved"], 0)
        self.assertEqual(free["decreased"], 1)
        self.assertEqual(free["min_delta_ns"], -.02)
        self.assertEqual(free["max_delta_ns"], 0)

    def test_unreported(self):
        summary = changes(INITIAL, FINAL, SELECTION)["groups"]
        self.assertEqual(summary["short"], dict(before=1, after=0, paired=0,
                         improved=0, decreased=0, min_delta_ns=None, max_delta_ns=None))

    def test_equal_slacks(self):
        values = {"b": (.6, "ff"), "a": (.6, "ff")}
        self.assertEqual(endpoint(values, {})["pin"], "a")

    def test_cell_changed(self):
        data = deepcopy(FINAL)
        data["gate/GATE"] = (.44, "other")
        with self.assertRaisesRegex(ValueError, "Changed endpoint type"):
            changes(INITIAL, data, SELECTION)


if __name__ == "__main__":
    unittest.main()
