"""Drive selection, connection checking and invalid replacements."""

import unittest

from repair import configuration, verify_buffers
from strength import candidates


class StrongerCells(unittest.TestCase):
    def test_consider_internal_gate_outputs_once(self):
        path = """Startpoint: A
   2 0.089 1.16 1.07 18.0 ^ _14_/Y (sg13cmos5l_a21oi_1)
   2 0.080 1.16 1.07 18.0 ^ _14_/Y (sg13cmos5l_a21oi_1)
   1 0.020 1.16 1.07 18.0 ^ _99_/Q (sg13cmos5l_dfrbpq_1)
   1 0.239 1.52 1.06 17.0 ^ input15974/X (sg13cmos5l_buf_1)
   1 0.050 1.10 0.11 18.0 ^ _08_/Y (sg13cmos5l_nand2_1)
   1 0.050 1.10 1.07 18.0 ^ clkbuf_leaf_3_clk/X (sg13cmos5l_buf_8)
   5 0.110 0.70 0.73 19.0 ^ place7/X (sg13cmos5l_buf_1)
   2 0.011 0.80 1.11 19.0 ^ _18_/X (sg13cmos5l_or2_1)
   19.0 data arrival time
   5 0.110 0.70 0.73 19.0 ^ place8/X (sg13cmos5l_buf_1)
"""
        self.assertEqual(list(candidates(path)), [
            ("_14_", "sg13cmos5l_a21oi_1", "sg13cmos5l_a21oi_2"),
            ("input15974", "sg13cmos5l_buf_1", "sg13cmos5l_buf_2"),
            ("place7", "sg13cmos5l_buf_1", "sg13cmos5l_buf_2"),
        ])

    def test_route_only_the_selected_sizes(self):
        sizes = {"gate": ("sg13cmos5l_or2_1", "sg13cmos5l_or2_2")}
        orig = '{"meta":{"substituting_steps":{}},"CLOCK_PERIOD":25}'
        cfg = configuration(orig, [], sizes)
        self.assertEqual(cfg["MIMIC_REPAIR_SIZES"], ["gate", *sizes["gate"]])
        self.assertEqual(cfg["MIMIC_REPAIR_NETS"], [])
        self.assertEqual(cfg["CLOCK_PERIOD"], 25)

    def test_size_changes_must_preserve_logic_and_wiring(self):
        old = "sg13cmos5l_or2_1 gate (.A(a), .B(b), .X(c));"
        new = old.replace("_1 ", "_2 ")
        sizes = {"gate": ("sg13cmos5l_or2_1", "sg13cmos5l_or2_2")}
        self.assertEqual(verify_buffers(old, new, [], sizes), (1, 0))
        with self.assertRaises(ValueError):
            verify_buffers(old, new, [])
        with self.assertRaises(ValueError):
            verify_buffers(old, new.replace(".B(b)", ".B(a)"), [], sizes)
        with self.assertRaises(ValueError):
            verify_buffers(old, new.replace("or2", "and2"), [],
                           {"gate": ("sg13cmos5l_or2_1", "sg13cmos5l_and2_2")})


if __name__ == "__main__":
    unittest.main()
