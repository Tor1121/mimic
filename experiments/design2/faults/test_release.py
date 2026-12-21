"""The release proof cannot assume the difference away or skip a state input."""
import copy
import unittest

import release


class Release(unittest.TestCase):
    def setUp(self):
        ff = dict(type="$adff", parameters=dict(ARST_VALUE="0", ARST_POLARITY="0", CLK_POLARITY="1"),
                  connections=dict(ARST=[8], Q=[9], D=[12], CLK=[3]))
        self.gold = dict(netnames={"u_core.match_b_q": dict(bits=[9])}, cells={"match": ff})
        self.edited = copy.deepcopy(self.gold)
        self.edited["cells"]["match"]["parameters"]["ARST_VALUE"] = "1"

    def test_exactly_one_difference(self):
        release.check_pair(self.gold, self.edited)
        self.assertEqual(self.edited["cells"]["match"]["parameters"]["ARST_VALUE"], "1")
        with self.assertRaises(ValueError):
            release.check_pair(self.gold, self.gold)
        for name, bits in (("Q", [7]), ("D", [9]), ("ARST", [6])):
            other = copy.deepcopy(self.edited)
            other["cells"]["match"]["connections"][name] = bits
            with self.assertRaises(ValueError):
                release.check_pair(self.gold, other)

    def test_reject_another_difference(self):
        self.edited["cells"]["unseen"] = dict(type="$dff")
        with self.assertRaises(ValueError):
            release.check_pair(self.gold, self.edited)

    def test_never_credit_a_solver_error(self):
        for result in (None, "pad", "hold"):
            for text in ("", "timeout", "ERROR: no such design"):
                with self.assertRaises(ValueError):
                    release.verdict(text, result)
            good = "no model found: SUCCESS!"
            bad = "model found: FAIL!"
            text = "SAT proof finished - "
            release.verdict(text + (bad if result else good), result)
            with self.assertRaises(ValueError):
                release.verdict(text + (good if result else bad), result)


if __name__ == "__main__":
    unittest.main()
