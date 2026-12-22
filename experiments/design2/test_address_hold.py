"""Independently account for data, clock and the SRAM's slew-dependent hold time."""
import json
from pathlib import Path
import unittest

from reserve import address_hold as a


SAMPLE = """Startpoint: ff (rising edge-triggered flip-flop clocked by clk)
Endpoint: mem (rising edge-triggered flip-flop clocked by clk)
Path Group: clk
Path Type: min
0.021 0.001 0.900 ^ ff/CLK (cell)
0.040 0.010 2.000 ^ mem/A_ADDR[6] (ram)
2.000   data arrival time
0.020 0.001 1.200 ^ mem/A_CLK (ram)
0.250 1.450   clock uncertainty
0.000 1.450   clock reconvergence pessimism
0.200 1.650   library hold time
1.650   data required time
------------------------
1.650   data required time
-2.000  data arrival time
------------------------
0.350   slack (MET)
"""


class Constraint(unittest.TestCase):
    def test_interpolate_both_axes_in_the_right_order(self):
        table = ([.01, .03, .09], [.02, .06], [[.1, .0], [.4, .3], [.8, .7]])
        self.assertAlmostEqual(a.interpolate(table, .02, .04), .20)
        self.assertAlmostEqual(a.interpolate(table, .09, .02), .80)
        self.assertAlmostEqual(a.interpolate(table, .03, .06), .30)
        for point in ((.009, .02), (.03, .08), (.1, .04)):
            with self.assertRaises(ValueError):
                a.interpolate(table, *point)

    def test_pin_and_arithmetic(self):
        data = a.path(SAMPLE, "mem/A_ADDR[6]")
        self.assertEqual(data["source"], "ff")
        self.assertEqual(data["clock_slew_ns"], .020)
        self.assertEqual(data["data_slew_ns"], .040)
        self.assertEqual(data["slack_ns"], .350)
        for damaged in (SAMPLE + SAMPLE, SAMPLE.replace("[6]", "[5]"),
                        SAMPLE.replace("^ mem/A_ADDR", "v mem/A_ADDR"),
                        SAMPLE.replace("0.200", "0.201"), SAMPLE.replace("1.650", "1.656"),
                        SAMPLE.replace("0.350", "0.400"), SAMPLE.replace("mem/A_CLK", "other/A_CLK"),
                        SAMPLE.replace("Type: min", "Type: max")):
            with self.subTest(line=damaged), self.assertRaises(ValueError):
                a.path(damaged, "mem/A_ADDR[6]")

    def test_another_table_cannot_explain_the_reported_hold(self):
        data = a.path(SAMPLE, "mem/A_ADDR[6]")
        table = ([.01, .03], [.02, .06], [[.1, .0], [.4, .3]])
        self.assertAlmostEqual(a.check(table, data), .2)
        data["data_slew_ns"] = .041
        with self.assertRaises(ValueError):
            a.check(table, data)


    def test_reported_cost_of_the_faster_edge(self):
        lab = Path(__file__).resolve().parent
        r = json.loads((lab / "reserve/address-48.json").read_bytes())
        p = json.loads((lab / "reserve/paths-48.json").read_bytes())["after"]["worst_hold"]
        self.assertEqual(r["pin"], p["pin"])
        self.assertEqual(r["before"]["source"], r["after"]["source"])
        self.assertEqual(r["before"]["slack_ns"], p["same_pin_other_route_ns"])
        self.assertEqual(r["after"]["slack_ns"], p["slack_ns"])
        self.assertRegex(r["library_sha256"], "^[0-9a-f]{64}$")
        for side in ("before", "after"):
            t = r[side]
            self.assertAlmostEqual(t["interpolated_ns"], t["library_hold_ns"], delta=.000001)
            self.assertEqual(t["correction_ns"], 0)
            required = t["clock_ns"] + t["uncertainty_ns"] + t["library_hold_ns"]
            self.assertAlmostEqual(t["required_ns"], required, places=6)
            self.assertAlmostEqual(t["arrival_ns"] - required, t["slack_ns"], places=6)
        lines = (lab.parents[1] / "docs/codex-experiment-2.md").read_text().splitlines()
        for title, key in [("Address transition time", "data_slew"), ("Address arrival", "arrival"),
                           ("Memory clock arrival", "clock"), ("Clock uncertainty", "uncertainty"),
                           ("Hold time from memory model", "library_hold"),
                           ("Earliest allowed address change", "required"), ("Hold slack", "slack")]:
            x, y = [1000*r[k][key + "_ns"] for k in ("before", "after")]
            row = f"| {title} | {x:,.3f} | {y:,.3f} | {y-x:+,.3f} |"
            self.assertEqual(lines.count(row), 1, row)


if __name__ == "__main__":
    unittest.main()
