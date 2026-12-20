"""Keep the data proof tied to the controller used in the timing proofs."""
import hashlib
import json
from pathlib import Path
import unittest


HERE = Path(__file__).resolve().parent / "arrivals/stream"


class WordTransfers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = json.loads((HERE / "data.json").read_bytes())

    def test_controller_and_both_register_maps(self):
        timing = json.loads((HERE / "results.json").read_bytes())
        for name in ("data.v", "data.sby"):
            self.assertEqual(self.results["scripts"][name], hashlib.sha256((HERE / name).read_bytes()).hexdigest())
        for version, reference in [("base", "frozen"), ("routed", "combined")]:
            case = self.results[version]
            self.assertEqual(case["src"], timing[reference]["src"])
            self.assertEqual(case["files"], {"mimic_regs.vh": timing[reference]["registers"],
                                             "mimic_store.v": timing["shared"]["src/mimic_store.v"]})

    def test_proof_five_examples_and_two_wrong_words(self):
        for version in ("base", "routed"):
            case = self.results[version]
            self.assertTrue(case["correct"]["induction"])
            self.assertEqual(case["correct"]["depth"], 12)
            for job in ("correct", "cross", "half", "sample"):
                status = "PASS" if job in ("correct", "cross") else "FAIL"
                self.assertEqual(case[job]["result"], status)
                self.assertRegex(case[job]["log_sha256"], r"^[a-f0-9]{64}$")
            for job, steps in [("cross", [3, 46, 44, 44, 45]), ("half", [44]), ("sample", [46])]:
                traces = case[job]["traces"]
                self.assertEqual([r["bound"] for r in traces], steps)
                self.assertEqual(len({r["sha256"] for r in traces}), len(steps))
                if job == "cross":
                    self.assertEqual([r["index"] for r in traces], list(range(5)))


if __name__ == "__main__":
    unittest.main()
