"""Check why extra hold was left out of the combined candidate."""
import json
from pathlib import Path
import unittest

from reserve import choose, overlap


class OverlapTests(unittest.TestCase):
    def test_reject_every_short_and_late_pin(self):
        def register(t):
            return t, choose.REGISTER

        early = {"a/D": register(0.2), "b/D": register(0.27), "c/RESET_B": register(0.45)}
        late = {"a/D": register(1.1), "b/D": register(1.19), "c/RESET_B": register(2)}
        for trial in overlap.check(early, late):
            self.assertEqual([r["pin"] for r in trial["rejected"]], ["a/D", "b/D"])
            self.assertIsNone(trial["selected"])
        early["a/D"] = register(0.275)
        late["b/D"] = register(1.2)
        for trial in overlap.check(early, late):
            self.assertEqual(trial["selected"], 2)
        early["a/D"] = (0.2, choose.GATE)
        with self.assertRaisesRegex(ValueError, "type"):
            overlap.check(early, late)

    def test_combined_reports(self):
        lab = Path(__file__).resolve().parent
        records = json.loads((lab / "reserve/overlap.json").read_bytes())
        for row, q, below, selected in zip(records, (40, 47, 48), (86, 54, 229), (133, 87, None), strict=True):
            ref = json.loads((lab / f"results/routed-{q}.json").read_bytes())
            for key in ("src", "nl_sha256", "request"):
                self.assertEqual(row[key], ref[key])
            self.assertEqual((row["hold_paths"], row["setup_paths"]), (2000, 2000))
            self.assertEqual(row["below_target"], below)
            self.assertEqual([item["reset_guard_ns"] for item in row["cases"]], [None, 0.4])
            for item in row["cases"]:
                self.assertEqual(item["selected"], selected)
                pairs = [(p["hold_ns"], p["setup_ns"]) for p in item["rejected"]]
                self.assertEqual(pairs, [(0.231743, 1.119704), (0.263249, 1.096657)] if q == 48 else [])


if __name__ == "__main__":
    unittest.main()
