"""Check the observer independently of the size of the fault list."""
import unittest

import outputs


class Outputs(unittest.TestCase):
    def test_only_visible_changes_count(self):
        for a in range(8):
            for b in range(8):
                left = (a >> 2, bool(a & 2), a & 1 if a & 2 else None)
                right = (b >> 2, bool(b & 2), b & 1 if b & 2 else None)
                self.assertEqual(outputs.visible(a, b), left != right)

    def test_join_keeps_the_first_witness(self):
        ordinary = {"found": {"58": [2, "first", 0, 1, 6, 2]}, "quiet": [57, 59], "edits": 3}
        extra = {"found": {"58": [2, "more", 1, 1, 7, 3], "59": [0, "more", 0, 2, 2, 0]},
                 "quiet": [57], "edits": 3}
        observed = outputs.first_hits([ordinary, extra], {57, 58, 59}, {57})
        self.assertEqual(observed[58], [0, *ordinary["found"]["58"]])
        self.assertEqual(observed[59], [1, *extra["found"]["59"]])
        for wrong in [dict(extra, quiet=[]), dict(extra, quiet=[57, 58]), dict(extra, edits=2)]:
            with self.assertRaises(ValueError):
                outputs.first_hits([ordinary, wrong], {57, 58, 59}, {57})
        for proof in [set(), {58}, {57, 59}]:
            with self.assertRaises(ValueError):
                outputs.first_hits([ordinary, extra], {57, 58, 59}, proof)

    def test_no_deduction_from_a_quiet_trace(self):
        original = [(2, 0, 1, 1, 0), (2, 1, 0, 0, 7)]
        valid = "found 3 1 7 6\ndone 2\n"
        self.assertEqual(outputs.read_log(valid, original, [3]), {3: (1, 7, 6)})
        self.assertEqual(outputs.read_log("done 2\n", original, [3]), {})
        for log in ["found 3 0 0 1\ndone 2", "found 3 0 7 6\ndone 2", "done 1",
                    "found 3 2 7 6\ndone 2", "found 4 1 7 6\ndone 2",
                    "found 3 1 7 6\n" + valid, "found 3 1 7 6"]:
            with self.assertRaises(ValueError):
                outputs.read_log(log, original, [3])


if __name__ == "__main__":
    unittest.main()
