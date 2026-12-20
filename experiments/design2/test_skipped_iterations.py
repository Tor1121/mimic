"""A skipped pass has its own message and cannot contribute a violation count."""
import unittest

from first_route import first_route
from test_first_route import LOG


FIRST = "[INFO DRT-0195] Start 0th optimization iteration."
PREFIX = """[INFO DRT-0195] Start 0th optimization iteration.
[INFO DRT-0199] Number of violations = 22.
[INFO DRT-0200] Skipping iteration 1
[INFO DRT-0200] Skipping iteration 2
[INFO DRT-0195] Start 3rd guides tiles iteration."""


class SkippedTests(unittest.TestCase):
    def test_keep_only_actual_measurements(self):
        text = LOG.replace(FIRST, PREFIX)
        row = first_route(text + LOG)
        self.assertEqual(row["skipped_iterations"], [1, 2])
        self.assertEqual(row["measured_iterations"], [0, 3])
        self.assertEqual(row["violations_by_iteration"], [22, 3])
        self.assertEqual(row["final_violations"], first_route(LOG)["final_violations"])
        self.assertNotIn("skipped_iterations", first_route(LOG))

    def test_silence_is_not_a_skip(self):
        text = LOG.replace(FIRST, PREFIX)
        for wrong in (
            text.replace("DRT-0200", "DRT-0201"),
            text.replace("Skipping iteration 2", "Skipping iteration 3"),
            text.replace("Start 3rd", "Start 4th"),
            text.replace("Skipping iteration 2", "Skipping iteration 1"),
            text.replace("Skipping iteration 2", "Skipping iteration 2\n"
                         "[INFO DRT-0199] Number of violations = 3."),
            text.replace("DRT-0199] Number of violations = 22.", "DRT-0199] missing")
                .replace("Skipping iteration 1", "Skipping iteration 1\n"
                         "[INFO DRT-0199] Number of violations = 22."),
            text.replace(FIRST, "[INFO DRT-0200] Skipping iteration 0"),
        ):
            with self.subTest(log=wrong), self.assertRaisesRegex(ValueError, "Missing iteration"):
                first_route(wrong)


if __name__ == "__main__":
    unittest.main()
