"""Cross-check the combined build against the frozen trials and the larger software suite."""
import json
import unittest

from combine import SPEC
from prepare import HERE


def read(path):
    return json.loads((HERE / path).read_text())


class CombinedChecks(unittest.TestCase):
    def setUp(self):
        self.data = read("combined/checks.json")

    def test_same_simulator_for_all_frozen_inputs(self):
        result = self.data
        for field in ("source", "staged_tree", "features", "base"):
            self.assertEqual(result[field], SPEC[field])
        binary = result["binary_sha256"]
        self.assertRegex(binary, "^[0-9a-f]{64}$")
        software = read("software.json")["trials"]["match"]["frozen_model"]
        heldout = read("heldout.json")
        for name, record in [("suite", software), ("heldout", heldout["trials"]["match"])]:
            self.assertNotEqual(binary, record["binary_sha256"])
            self.assertEqual(result["frozen_" + name], dict(record, binary_sha256=binary))
        self.assertEqual(result["heldout"], heldout["existing"])
        self.assertEqual(result["heldout_results"], dict(passed=727, expected=6))
        self.assertEqual(sum(result["heldout_results"].values()),
                         sum(rec["cases"] for rec in result["heldout"].values()))
        current = result["frozen_current"]
        self.assertEqual(current["binary_sha256"], binary)
        self.assertEqual(current["differences"], 0)
        self.assertRegex(current["stream_manifest_sha256"], "^[0-9a-f]{64}$")
        self.assertNotEqual(current["stream_manifest_sha256"], software["stream_manifest_sha256"])
        self.assertGreater(current["test_rows"], software["test_rows"])
        for key, other in (("test_rows", "cases"), ("chips", "chips"), ("clocks", "clocks")):
            self.assertEqual(current[key], result["replay"]["existing"][other])

    def test_replay_includes_every_new_case(self):
        run = self.data["replay"]
        self.assertEqual(run["new"], self.data["focused"])
        for field, total in (("cases", 35), ("chips", 68), ("clocks", 728744)):
            self.assertEqual(run["new"][field], total)
            self.assertEqual(run["existing"][field] + total, run["combined"][field])
        for group, results in (("existing", "existing_results"), ("combined", "results")):
            self.assertEqual(run[results]["expected"], 32)
            self.assertEqual(sum(run[results].values()), run[group]["cases"])
        self.assertGreater(run["pinned"]["clocks"], 0)
        self.assertLess(run["pinned"]["cases"], run["existing"]["cases"])

    def test_standing_checks_and_extra_features(self):
        old = read("checks.json")["match"]
        case = self.data
        for key in ("linux", "chip", "extra_pins", "fpga_wrapper", "formal_tasks",
                    "watchdog_mutation", "additional_fault_proofs", "program_negative_controls",
                    "program_proofs_and_covers"):
            self.assertEqual(case[key], old[key])
        self.assertEqual(case["lint"], "pass")
        self.assertEqual(case["pico"], dict(old["pico"], extra_assembler_tests=70))
        self.assertEqual(case["controls"], dict(comparators=2, word_bits=32, examples=4, faults=2,
                                                fills=["zero", "one"]))
        self.assertEqual(case["alignment"], dict(default=True, parametric=True, controls=2))
        self.assertEqual(case["step_proofs"], dict(proven=30, controls=30))
        for mode in ("lockstep_ff", "lockstep_latch"):
            self.assertEqual(case[mode], dict(old[mode], new=4))
        self.assertEqual(case["receiver_proof"], dict(proven=2, covered=2))
        self.assertEqual(case["vga"]["tests"], [3, 3])
        self.assertEqual(case["vga"]["pictures"], 2)
        self.assertEqual(case["vga"]["samples"], 11924015)
        self.assertEqual(case["vga"]["replay"]["clocks"], 4656692)
        self.assertEqual(case["tutorial"]["clocks"], 27976)
        self.assertEqual(case["tutorial"]["wire_tests"], 7)
        self.assertEqual(case["tutorial"]["other_clocks"], 33500)
        self.assertRegex(case["tutorial"]["dmx_vcd_sha256"], "^[0-9a-f]{64}$")
        self.assertEqual(case["layout_tools"], 35)
        self.assertEqual(case["legacy_proof"], dict(added=38, at_reset=38, shared=5380,
                         zero=True, one=True, negative=["0x67", "0x69"]))
        self.assertEqual([test.split(".")[0] for test in case["feature_pins"]],
                         ["combined_pins", "match_pins", "mrx48_pins", "mrx_track_pins",
                          "exchange_pins", "burst_pins"])


if __name__ == "__main__":
    unittest.main()
