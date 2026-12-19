"""The experimental obstacle fix has to leave the placement unchanged."""
import json
import unittest

from prepare import HERE, TRIALS


class Guides(unittest.TestCase):
    def test_only_rebuild_affected_guides(self):
        records = json.loads((HERE / "timing/guides.json").read_text())
        self.assertEqual(set(records), {"store", "fifth", "match"})
        for name, row in records.items():
            with self.subTest(name=name):
                self.assertEqual(row["source"], TRIALS[name]["source"])
                self.assertTrue(row["identical_def"])
                self.assertEqual(row["nets_changed_on_second_pass"], 0)
                self.assertRegex(row["input_odb_sha256"], "^[a-f0-9]{64}$")
                if name == "match":
                    self.assertEqual(row["affected_nets"], 0)
                    self.assertEqual(row["guides_added"] + row["guides_removed"], 0)
                else:
                    self.assertGreater(row["affected_nets"], 0)
                    self.assertGreater(row["guides_added"], row["affected_nets"])
                    self.assertGreater(row["guides_removed"], row["affected_nets"])
                    self.assertEqual(row["src"], TRIALS[name]["timing"]["edge"]["source"])
                    self.assertRegex(row["step_output_odb_sha256"], "^[a-f0-9]{64}$")
                    self.assertNotEqual(row["input_odb_sha256"], row["step_output_odb_sha256"])
        placed = json.loads((HERE / "failed/fifth-placement.json").read_text())
        self.assertEqual(records["fifth"]["input_odb_sha256"], placed["before_repair_sha256"]["odb"])
