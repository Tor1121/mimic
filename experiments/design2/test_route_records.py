"""Cross-check the published layout and diagnostic records across density requests."""
import json
from pathlib import Path
import unittest

from measure import KEYS
from prepare import TRIALS

RESULTS = Path(__file__).resolve().parent / "results"


class RouteRecords(unittest.TestCase):
    def inputs(self, digests):
        self.assertEqual(set(digests), {"odb", "def", "nl", "pnl", "sdc"})
        for digest in digests.values():
            self.assertRegex(digest, r"^[0-9a-f]{64}$")

    def test_request_and_source(self):
        for feature in TRIALS:
            rows = list(RESULTS.glob(f"{feature}-*.json"))
            if not rows:
                continue
            with self.subTest(feature=feature):
                self.assertEqual({p.stem for p in rows},
                                 {f"{feature}-{d}" for d in (40, 47, 48)})
            for path in rows:
                with self.subTest(name=path.name):
                    row = json.loads(path.read_text())
                    self.assertEqual(row["src"], TRIALS[feature]["source"])
                    self.assertEqual(row["request"], int(path.stem.split("-")[1]))
                    if "after_repair_sha256" in row:
                        self.inputs(row["after_repair_sha256"])
                    if "diagnostic" in row:
                        self.check_diagnostic(feature, row)
                    elif "resume" in row:
                        self.check_resume(feature, row)
                    elif "before_repair_sha256" in row:
                        self.inputs(row["before_repair_sha256"])

    def check_diagnostic(self, feature, row):
        """The power study must not turn a failed repair into a passing build."""
        proof = row["diagnostic"]
        self.assertEqual(row["stopped_at"], "Project.RepairRouting")
        self.assertEqual(row["diagnostic_status"], 0)
        self.assertNotEqual(proof["previous_run_exit_code"], 0)
        self.assertNotIn("gds_sha256", row)
        if proof.get("shared_failed_repair"):
            self.assertEqual(row["scope"], "shared_probe_through_ir")
            self.assertIsNone(row["librelane_status"])
            self.assertEqual(proof["independent_placement_exit_code"], 0)
        else:
            self.assertEqual(row["scope"], "diagnostic_through_ir")
            self.assertEqual(row["librelane_status"], proof["previous_run_exit_code"])
        source = proof["source_of_pre_fill_route"]
        self.assertIn(source, {f"nd{feature}{d}" for d in (40, 47, 48)})
        other = json.loads((RESULTS / f"{feature}-{source[-2:]}.json").read_text())
        original = other["diagnostic"]
        self.assertEqual(original["source_of_pre_fill_route"], source)
        self.assertEqual(row["initial"], other["initial"])
        self.inputs(proof["original_before_repair_sha256"])
        self.assertEqual(proof["original_before_repair_sha256"],
                         proof["other_before_repair_sha256"])
        self.assertEqual(proof["other_before_repair_sha256"],
                         original["original_before_repair_sha256"])
        self.inputs(proof["before_fill_sha256"])
        self.assertEqual(proof["before_fill_sha256"], original["before_fill_sha256"])
        self.assertEqual(proof["trial_values"], {field: row[field] for field in KEYS})
        self.assertEqual(proof["trial_values"], original["trial_values"])

    def check_resume(self, feature, row):
        proof = row["resume"]
        self.inputs(proof["before_repair_sha256"])
        self.inputs(proof["resume_inputs_sha256"])
        self.assertTrue(proof["same_source_and_settings_except_density"])
        if proof["shared_repair"]:
            self.assertEqual(proof["primary"], f"nd{feature}40")
            primary = json.loads((RESULTS / f"{feature}-40.json").read_text())
            self.assertEqual(primary["initial"], row["initial"])
            self.assertEqual(primary["after_repair_sha256"], row["after_repair_sha256"])
            self.assertEqual(proof["resume_inputs_sha256"], row["after_repair_sha256"])
            self.assertEqual(proof["before_repair_sha256"], proof["primary_sha256"])
            self.assertEqual(proof["primary_sha256"], primary["before_repair_sha256"])
        else:
            self.assertEqual(proof["before_repair_sha256"], proof["resume_inputs_sha256"])


if __name__ == "__main__":
    unittest.main()
