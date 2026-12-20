"""An early reset release can move after other branches begin to share a delay."""
import json
from pathlib import Path
import unittest

from reserve import choose


class ResetReserve(unittest.TestCase):
    def setUp(self):
        self.early = {
            "a/RESET_B": (0.347979, choose.REGISTER),
            "b/RESET_B": (0.339951, choose.REGISTER),
            "c/RESET_B": (0.400, choose.REGISTER),
            "d/RESET_B": (0.270, choose.REGISTER),
            "e/RESET_B": (0.310, choose.REGISTER),
            "f/RESET_B": (0.085, choose.REGISTER),
            "g/D": (0.347979, choose.REGISTER),
            "h/D": (0.270, choose.REGISTER),
            "i/D": (0.310, choose.REGISTER),
            "j/RESET_B": (0.52, choose.REGISTER),
        }
        self.late = {"h/D": (3.0, choose.REGISTER)}

    def test_only_reset_receivers_change(self):
        ordinary = choose.select(self.early, self.late, 0.33)
        extra = choose.select(self.early, self.late, 0.33, 0.40)
        self.assertEqual(set(extra) - set(ordinary), {"a/RESET_B", "b/RESET_B"})
        self.assertEqual(extra, {
            "a/RESET_B": "medium", "b/RESET_B": "medium", "d/RESET_B": "long",
            "e/RESET_B": "medium", "f/RESET_B": "pair", "h/D": "medium", "i/D": "short"
        })

    def test_keep_the_setup_check(self):
        self.late["a/RESET_B"] = (0.9, choose.REGISTER)
        self.assertEqual(choose.select(self.early, self.late, 0.33, 0.40)["a/RESET_B"], "small")
        self.late["d/RESET_B"] = (0.9, choose.REGISTER)
        with self.assertRaisesRegex(ValueError, "Short and late"):
            choose.select(self.early, self.late, 0.33, 0.40)

    def test_reset_only_route(self):
        path = Path(__file__).parent / "reserve/results"
        first = json.loads((path / "guard330-48.json").read_text())
        second = json.loads((path / "reset400-48.json").read_text())
        a, b = first["selection"], second["selection"]
        self.assertEqual(a["inputs_sha256"], b["inputs_sha256"])
        self.assertEqual(b["reset_guard_ns"], 0.400)
        self.assertEqual(b["ports"], dict(a["ports"], RESET_B=a["ports"]["RESET_B"] + 3))
        self.assertEqual(second["remaining_below_target"], 0)
        self.assertGreaterEqual(second["hold_ns"], 0.30)
        self.assertEqual(second["fanout"], 1)
        self.assertEqual(second["diodes_after"] - second["diodes_before"], 7)
        self.assertEqual(sum(second["branches"].values()), 251)

    def test_do_not_extrapolate_a_partial_report(self):
        for limit in (0.32, 0.41):
            with self.assertRaisesRegex(ValueError, "reset threshold"):
                choose.select(self.early, self.late, 0.33, limit)
        self.early["x/D"] = (2.0, choose.REGISTER)
        del self.early["j/RESET_B"]
        with self.assertRaisesRegex(ValueError, "Need more reset paths"):
            choose.select(self.early, self.late, 0.33, 0.40)


if __name__ == "__main__":
    unittest.main()
