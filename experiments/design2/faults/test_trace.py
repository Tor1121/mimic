"""A real failure can list two traces. Attribute it to the one from reset."""
import unittest

from campaign import formal_result


class Trace(unittest.TestCase):
    def test_base_case_only(self):
        bad = "engine_0.induction: Assert failed in compare: mrx_props.v:13.5\n"
        real = "engine_0.basecase: Assert failed in compare: mrx_props.v:21.3\n"
        end = "DONE (FAIL, rc=2)"
        self.assertEqual(formal_result(2, bad + real + end, True), "mrx_props.v:21.3")
        with self.assertRaises(ValueError):
            formal_result(2, bad + end, True)


if __name__ == "__main__":
    unittest.main()
