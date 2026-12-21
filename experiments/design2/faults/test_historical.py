"""Tie each inherited verdict to this execution of the original proof."""
import unittest

import historical


class Previous(unittest.TestCase):
    def test_only_completed_sby_jobs(self):
        first = "mimic_core.v:351:53 - -> +"
        ok = "SBY 17:19:15 [check] DONE (PASS, rc=0)"
        log = [first, "SBY 17:19:15 [check] Checking", ok]
        self.assertEqual(historical.completed(log), {first})
        for bad in (log[:2], log + log, [ok], [first, "mimic_sm", ok],
                    [first, ok.replace("PASS", "UNKNOWN")]):
            with self.assertRaises(ValueError):
                historical.completed(bad)

    def test_control_must_fail(self):
        label = "mimic_mrx.v:54:21 1'b0 -> 1'b1"
        log = [label, "  control at 63: mid = edg -> mid = ~edg", "PASS, control detected"]
        self.assertEqual(historical.controlled(log), {label})
        for bad in (log[:-1], log + log, [label, log[-1]], [label, log[1], "PASS"]):
            with self.assertRaises(ValueError):
                historical.controlled(bad)

    def test_grouped_proofs(self):
        proof = "mimic_sm.v:602:35 and 615:37"
        labels = {"mimic_sm", "mimic_store", proof}
        self.assertEqual(historical.support("mimic_sm.v:615:37 27'd0 -> 27'd1", labels), proof)
        self.assertEqual(historical.support("mimic_store.v:217:14 if (m_ren) -> if (1'b1)",
                                            labels), "mimic_store")
        for edit in ["mimic_core.v:351:53 - -> +", "mimic_sm.v:615:36", "mimic_sm.v:615:37"]:
            with self.assertRaises(ValueError):
                historical.support(edit, labels - {proof})


if __name__ == "__main__":
    unittest.main()
