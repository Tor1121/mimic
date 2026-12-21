"""A missing result or a tool failure must never count as a detection."""
import unittest

from campaign import formal_result, simulation_result


class Results(unittest.TestCase):
    def test_counterexample_required(self):
        failure = "Assert failed in receive_check: mrx48_props.v:39.4-39.18 (x)\nDONE (FAIL, rc=2)"
        self.assertFalse(formal_result(0, "DONE (PASS, rc=0)", False))
        self.assertIn("mrx48_props.v:39", formal_result(2, failure, True))
        for code, log, trace in [(2, failure, False), (2, "DONE (FAIL, rc=2)", True),
                                 (1, "ERROR", True), (124, failure, True),
                                 (0, "step timed out", False), (-9, "", False)]:
            with self.assertRaises(ValueError):
                formal_result(code, log, trace)

    def test_test_result_required(self):
        case = '<testcase name="both_clocks" classname="mrx48">{}</testcase>'
        fail = case.format('<failure error_type="AssertionError" error_msg="cycle 45: wrong value"/>')
        self.assertIn("cycle 45", simulation_result(2, fail, "both_clocks"))
        self.assertFalse(simulation_result(0, case.format(""), "both_clocks"))
        for code, data in [(124, fail), (1, case.format("")), (2, case.format("<skipped/>")),
                           (0, case.format("<error/>")), (2, fail.replace("AssertionError", "ImportError")),
                           (0, case.replace("both_clocks", "other").format(""))]:
            with self.assertRaises(ValueError):
                simulation_result(code, data, "both_clocks")


if __name__ == "__main__":
    unittest.main()
