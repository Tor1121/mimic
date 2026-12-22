"""The macro always produces boxes. An empty report can mean a killed tool."""
from copy import deepcopy
import unittest

from reserve import decision


class CompleteDRC(unittest.TestCase):
    def test_zero_boxes_even_if_metrics_agree(self):
        row = deepcopy(decision.baseline(47))
        row["magic__drc_error__count"] = row["checks"]["magic_inside"] = 0
        self.assertFalse(decision.checks_pass(row))

    def test_run_completed_before_the_counts_are_accepted(self):
        from reserve.completion import count

        log = ("[INFO] COUNT: 23\n[INFO] DRC Checking DONE (reports/drc.magic.rpt)\n"
               "[INFO] Saving mag view with DRC errors (view)\n[INFO] Saved\n")
        report = "box\n[INFO] COUNT: 23\n"
        self.assertEqual(count(log, report, 23, 23), 23)
        for data in [
                ("", "", 0, 0), (log, "", 23, 23), ("", report, 23, 23),
                (log, report, 24, 23), (log, report, 23, 24),
                (log.replace("23", "24"), report, 23, 23),
                (log, report.replace("23", "24"), 23, 23),
                (log, report + report, 23, 23), (log + log, report, 23, 23),
                (log.replace("DONE", "STARTED"), report, 23, 23),
                (log.replace("Saved", "Saving"), report, 23, 23),
                ("\n".join(reversed(log.splitlines())), report, 23, 23),
                (log.replace("23", "0"), report.replace("23", "0"), 0, 0)]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                count(*data)

    def test_combined_build_needs_a_matching_completion_record(self):
        row = deepcopy(decision.baseline(47))
        row["selection"] = {}
        self.assertFalse(decision.checks_pass(row))
        evidence = row["drc_report"] = {
            "boxes": row["checks"]["magic_inside"],
            "def_sha256": row["def_sha256"],
            "report_sha256": "f" * 64, "log_sha256": "a" * 64}
        self.assertTrue(decision.checks_pass(row))
        for field in list(evidence):
            with self.subTest(field=field):
                broken = dict(row, drc_report=dict(evidence, **{field: None}))
                self.assertFalse(decision.checks_pass(broken))
