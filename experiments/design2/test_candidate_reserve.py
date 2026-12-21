"""Only the paired timing window permits a smaller delay on a data pin."""
import json
import unittest

from reserve import choose, stage


class CandidateReserve(unittest.TestCase):
    def setUp(self):
        sample = json.loads((stage.HERE / "overlap.json").read_bytes())[-1]
        assert sample["request"] == 48
        self.a, self.b = sample["cases"][1]["rejected"]
        self.early = {p["pin"]: (p["hold_ns"], choose.REGISTER) for p in (self.a, self.b)}
        self.late = {p["pin"]: (p["setup_ns"], choose.REGISTER) for p in (self.a, self.b)}
        self.early["other/RESET_B"] = (0.480, choose.REGISTER)
        self.late["other/RESET_B"] = (3.2, choose.REGISTER)

    def test_previous_rule_still_rejects(self):
        with self.assertRaisesRegex(ValueError, "Short and late"):
            choose.select(self.early, self.late, .33, .40)
        self.assertEqual(choose.select(self.early, self.late, .33, .40, paired=True),
                         {self.a["pin"]: "medium", self.b["pin"]: "medium"})

    def test_do_not_extrapolate(self):
        for pin, early, late in (("a/D", .224, 1.10), ("a/D", .245, 1.079),
                                 ("a/RESET_B", .245, 1.11)):
            with self.subTest(pin=pin, early=early, late=late):
                with self.assertRaisesRegex(ValueError, "Short and late"):
                    choose.select({**self.early, pin: (early, choose.REGISTER)},
                                  {**self.late, pin: (late, choose.REGISTER)}, .33, .40, paired=True)

    def test_normal_delays_do_not_change(self):
        early = {"d/D": (.195, choose.REGISTER), "f/D": (.315, choose.REGISTER),
                 "e/D": (.257, choose.REGISTER), "z/RESET_B": (.450, choose.REGISTER),
                 "s/RESET_B": (.347, choose.REGISTER), "a/D": (.293, choose.REGISTER)}
        late = {"a/D": (.890, choose.REGISTER), "d/D": (1.9, choose.REGISTER)}
        self.assertEqual(choose.select(early, late, .33, .40),
                         choose.select(early, late, .33, .40, paired=True))

    def test_dual_feature_source(self):
        ref, tree = stage.design(True)
        self.assertEqual(stage.design(False), (stage.MAIN, stage.SRC))
        self.assertNotEqual(tree, stage.SRC)
        expected = json.loads((stage.HERE.parent / "combined/reader3.json").read_bytes())
        self.assertEqual(tree, expected["source"])
        self.assertEqual(len(ref), 40)


if __name__ == "__main__":
    unittest.main()
