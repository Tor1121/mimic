"""Reject a connected wire hidden among the clock tree loads."""
from copy import deepcopy
import unittest

import corners

NETLIST = """module wrapper (clk, ena);
input ena;
sg13cmos5l_inv_2 clkload51 (.A(clknet0));
sg13cmos5l_buf_4 clkload7 (.A(clknet1));
endmodule
"""


class TimingReports(unittest.TestCase):
    def test_only_unconnected_outputs_explain_the_filter(self):
        names = ["ena", "clkload7/X", "clkload51/Y"]
        self.assertEqual(corners.unused(NETLIST, names), 2)
        for pins in (names[:-1], names + ["ena"], names + ["pad/X"], names[1:]):
            with self.assertRaises(ValueError):
                corners.unused(NETLIST, pins)
        for circuit in (NETLIST.replace("clknet0", "ena"),
                        NETLIST.replace("clknet0)", "clknet0), .Y(out)"),
                        NETLIST.replace("inv_2", "buf_2")):
            with self.assertRaises(ValueError):
                corners.unused(circuit, names)

    def test_cross_check_all_corners_and_the_final_netlist(self):
        sample = dict(setup_ns=0.55, hold_ns=0.18, **dict.fromkeys(corners.COUNTERS, 0))
        detail = {key: sample.copy() for key in corners.CORNERS}
        detail.update(sta_sha256="a" * 64, nl_sha256="b" * 64, unused_clock_outputs=2)
        row = dict(corners=detail, nl_sha256=detail["nl_sha256"], setup_ns=0.55, hold_ns=0.18)
        self.assertTrue(corners.verified(row))
        for broken in (dict(row, setup_ns=0.56), dict(row, hold_ns=0.19), dict(row, nl_sha256="c" * 64)):
            self.assertFalse(corners.verified(broken))
        for name in corners.CORNERS:
            for key in sample:
                bad = deepcopy(row)
                bad["corners"][name][key] = -1
                self.assertFalse(corners.verified(bad))
                del bad["corners"][name][key]
                self.assertFalse(corners.verified(bad))


if __name__ == "__main__":
    unittest.main()
