"""Require the protocol demonstration and standing checks on each trial source."""
import json
import unittest

from prepare import HERE, TRIALS


class TrialChecks(unittest.TestCase):
    def test_every_trial(self):
        records = json.loads((HERE / "checks.json").read_text())
        self.assertEqual(records.keys(), TRIALS.keys())
        for name, case in TRIALS.items():
            with self.subTest(name=name):
                result = records[name]
                self.assertEqual(result["src"], case["source"])
                self.assertEqual(result["chip"], 58)
                self.assertEqual(sum(result["extra_pins"].values()), 7)
                test, = result["feature_pins"]
                self.assertEqual(test.split(".")[0], case["pins"])
                self.assertEqual(result["watchdog_mutation"], dict(clean=35, fault_found=34))
                self.assertEqual(result["fpga_wrapper"], {"24MHz": 6, "48MHz": 3})
                for key in ("lockstep_ff", "lockstep_latch"):
                    self.assertEqual(result[key], dict(new=1, existing=15, extra=36,
                                                       random_clocks=109379))
                self.assertEqual(result["make_formal"], "pass")
                self.assertEqual(result["formal_tasks"], {"pass": 46, "expected_counterexamples": 3})
                self.assertTrue(result["legacy_proof"]["zero"] and result["legacy_proof"]["one"])
                self.assertEqual(result["legacy_proof"]["shared"], 5380)
                self.assertEqual(result["program_proofs_and_covers"], 11)
                self.assertEqual(result["program_negative_controls"], 11)
        self.assertEqual(records["queue"]["packed_receive_formal"], 17)
        self.assertEqual(records["store"]["pdk_memory"], 16)


if __name__ == "__main__":
    unittest.main()
