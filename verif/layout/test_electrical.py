"""Run with python3 -m unittest discover -s verif/layout."""
import unittest

from electrical import connections, failures


class ElectricalReports(unittest.TestCase):
    def test_two_pins_on_one_net(self):
        pins, diodes = connections(r"""
 sg13cmos5l_inv_1 x (.Y(\sm[1].a ),
    .A(input_net));
 sg13cmos5l_buf_4 load (.A(\sm[1].a ), .X(branch));
 sg13cmos5l_antennanp diode (.A(\sm[1].a ));
""")
        self.assertEqual(pins["x/Y"], pins["load/A"])
        self.assertEqual(diodes["sm[1].a"], 1)
        self.assertNotIn("branch", diodes)

    def test_macro_buses_have_one_entry_per_bit(self):
        pins, _ = connections(r"""
 RM_IHPSG13_1P_1024x16_c2_bm_bist \u_core.u_sram (.A_CLK(clk),
    .A_ADDR({\u_core.adr[2] ,
    _17_,
    net9}));
 sg13cmos5l_dlhrq_1 \u_core.g_sm[0].u_latch (.D(_17_), .GATE(g), .Q(q));
""")
        self.assertEqual(pins["u_core.u_sram/A_ADDR[2]"], "u_core.adr[2]")
        self.assertEqual(pins["u_core.u_sram/A_ADDR[1]"], "_17_")
        self.assertEqual(pins["u_core.u_sram/A_ADDR[0]"], "net9")
        self.assertEqual(pins["u_core.g_sm[0].u_latch/D"], "_17_")

    def test_fanout_slack_can_be_blank(self):
        rows = list(failures("""
max slew
a/X 2.51 3.0 -0.49 (VIOLATED)
b/A 2.51 3.1 -0.59 (VIOLATED)
max fanout
x/Y    8   10   -2 (VIOLATED)
y/X    8    9      (VIOLATED)
max capacitance
z/Y 0.3 0.35 -0.05 (VIOLATED)
===========
unrelated 1 2 -1 (VIOLATED)
"""))
        self.assertEqual(rows, [
            ("slew", "a/X", 2.51, 3.0), ("slew", "b/A", 2.51, 3.1),
            ("fanout", "x/Y", 8, 10), ("fanout", "y/X", 8, 9), ("cap", "z/Y", .3, .35),
        ])
