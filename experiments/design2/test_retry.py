"""Only branch a failing signal when the two sides can both accommodate the diodes."""
import json
from pathlib import Path
import unittest

import corners
from reserve.retry import choose


class DiodeLoads(unittest.TestCase):
    def setUp(self):
        self.positions = {
            str(i): ("sg13cmos5l_buf_1", "PLACED", str(i * 12), "15", "N")
            for i in range(7)
        }
        self.loads = [f"{i}/A" for i in (1, 6, 3, 2, 5, 4)]

    def test_leave_room_on_both_branches(self):
        result = choose("0/X", self.loads, self.positions, 4, 8)
        self.assertEqual(result, ["6/A", "5/A", "4/A", "3/A"])
        self.assertLessEqual(len(result) + 4, 8)
        self.assertLessEqual(len(self.loads) - len(result) + 1 + 4, 8)
        self.assertEqual(choose("0/X", list(reversed(self.loads)), self.positions, 4, 8), result)

    def test_do_not_buffer_a_passing_signal(self):
        for diodes in (0, 1, 2):
            with self.assertRaisesRegex(ValueError, "Expected a fanout failure"):
                choose("0/X", self.loads, self.positions, diodes, 8)

    def test_abandon_an_unsafe_split(self):
        with self.assertRaisesRegex(ValueError, "One branch cannot fit"):
            choose("0/X", self.loads, self.positions, 5, 8)
        self.positions["3"] = ("ram", "FIXED", "36", "15", "N")
        with self.assertRaisesRegex(ValueError, "Not a standard cell"):
            choose("0/X", self.loads, self.positions, 4, 8)

    def test_reroute_uses_the_failing_reports_and_the_frozen_placement(self):
        results = Path(__file__).resolve().parent / "reserve/results"
        before = json.loads((results / "reset400-48.json").read_text())
        after = json.loads((results / "split-48.json").read_text())
        old, new = before["selection"], after["selection"]
        retry = new["retry"]
        self.assertEqual(retry["previous_nl_sha256"], before["nl_sha256"])
        self.assertEqual(retry["previous_selection_sha256"], old["selection_sha256"])
        self.assertNotEqual(old["selection_sha256"], new["selection_sha256"])
        self.assertEqual(set(retry["checks_sha256"]), set(corners.CORNERS))
        for field in ("inputs_sha256", "guard_ns", "reset_guard_ns", "request", "src"):
            self.assertEqual(new[field], old[field], field)
        self.assertEqual(retry["groups"], [{"loads": 6, "limit": 8, "diodes": 4, "moved": 4}])
        self.assertEqual(new["selected"], old["selected"] + 4)
        self.assertEqual(after["branches"]["small"], before["branches"]["small"] + 1)
        self.assertEqual(after["diodes_after"] - after["diodes_before"], 2)
        self.assertEqual(before["fanout"], 1)
        self.assertEqual(after["fanout"], 0)
        self.assertTrue(corners.verified(after))
        self.assertGreaterEqual(after["setup_ns"], 0.50)
        self.assertGreaterEqual(after["hold_ns"], 0.30)


if __name__ == "__main__":
    unittest.main()
