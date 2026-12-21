"""Check the three-placement rule without treating any partial result as a pass."""
from copy import deepcopy
import unittest

from reserve import decision


class Decision(unittest.TestCase):
    def test_full_precision(self):
        self.assertFalse(decision.timing(.499999999, .4))
        self.assertFalse(decision.timing(.51, .299999999))
        self.assertTrue(decision.timing(.5, .3))
        self.assertFalse(decision.timing(float("nan"), .4))

    def test_densities_and_order(self):
        trials = [dict(request=q, setup_ns=s, hold_ns=h) for q, s, h in
                  [(40, .9, .31), (47, .8, .32), (48, .7, .33)]]
        self.assertEqual(decision.choose(trials)["request"], 48)
        self.assertIsNone(decision.choose(trials[:2]))
        self.assertIsNone(decision.choose(trials + trials[:1]))
        self.assertIsNone(decision.choose([trials[0], trials[1], trials[1]]))
        self.assertIsNone(decision.choose([*trials[:2], dict(trials[2], hold_ns=.299)]))
        self.assertIsNone(decision.choose([*trials[:2], dict(trials[2], setup_ns=.499)]))

    def test_control_has_only_the_old_margin(self):
        for q in (40, 47, 48):
            base = decision.baseline(q)
            self.assertTrue(decision.checks_pass(base))
            self.assertFalse(decision.timing(base["setup_ns"], base["hold_ns"]))
            self.assertFalse(decision.checks_pass(dict(base, scope="through_ir")))

    def test_no_exceptions_by_rounding_or_by_totals(self):
        base = decision.baseline(47)
        for name in ("drc", "open", "antenna", "slew", "cap", "fanout", "grid",
                     "design__lvs_error__count", "magic__illegal_overlap__count"):
            self.assertFalse(decision.checks_pass(dict(base, **{name: 1})), name)
        for name, value in (("latches", 2962), ("equivalent_one", False), ("routed_gate", 63),
                            ("precheck", 9), ("magic_outside", 1), ("supply_stripes", 21),
                            ("mutant_rejected", False)):
            changed = deepcopy(base)
            changed["checks"][name] = value
            self.assertFalse(decision.checks_pass(changed), name)
        changed = deepcopy(base)
        changed["corners"][decision.FAST]["unexplained"] = 1
        self.assertFalse(decision.checks_pass(changed))
        self.assertFalse(decision.checks_pass(dict(base, hold_ns=.4)))


if __name__ == "__main__":
    unittest.main()
