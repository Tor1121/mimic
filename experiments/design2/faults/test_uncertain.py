"""Inconclusive induction cannot substitute for a trace or a clean control."""
import unittest

from campaign import Undecided, formal_result


class Uncertain(unittest.TestCase):
    def test_unknown(self):
        log = "Temporal induction failed\nDONE (UNKNOWN, rc=4)"
        with self.assertRaises(Undecided):
            formal_result(4, log, True)
        # An abnormal exit cannot be turned into an induction result.
        for code in (0, 1, 2, 124, -9):
            with self.assertRaises(ValueError) as trapped:
                formal_result(code, log, False)
            self.assertIs(type(trapped.exception), ValueError)


if __name__ == "__main__":
    unittest.main()
