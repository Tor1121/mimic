"""Which input timing claims still hold when the clock high time changes?"""
import hashlib
import itertools
import json
from pathlib import Path
import unittest

from sampling.bounds import enclose, sample
from sampling.loadcheck import disconnected, minimum_pulse

LAB = Path(__file__).resolve().parent


def read(path):
    return json.loads((LAB / path).read_text())


class Reports(unittest.TestCase):
    def test_rising_time_fixed_and_falling_time_rounded_outwards(self):
        self.assertEqual(sample((-32, 51), (-56, 81), 50), ((-32, 51), (-56, 81)))
        self.assertEqual(sample((-32, 51), (-56, 81), 45), ((-32, 51), (-1098, -960)))
        self.assertEqual(sample((-32, 51), (-56, 81), 55), ((-32, 51), (985, 1123)))
        low = ((-32, 51), (-56, 81), 45)
        high = ((-32, 51), (-56, 81), 55)
        self.assertEqual(enclose([high, low]), ((-32, 51), (-1098, 1123), 6159))
        with self.assertRaises(ValueError):
            sample((0, 0), (0, 0), 60)
        with self.assertRaises(ValueError):
            enclose([((1, 0), (2, 3), 45)])

    def test_no_connected_pin_excused_by_its_name(self):
        netlist = ("module m(ena); input ena;\n sg13cmos5l_inv_2 clkload1 (.A(ck));\n"
                   " sg13cmos5l_buf_4 clkload9 (.A(ck));\nendmodule\n")
        sdc = "set_driving_cell -lib_cell sg13cmos5l_buf_4 -pin {X} [get_ports {ena}]\n"
        report = "No paths found.\n\nmin capacitance\nPin Limit Cap Slack\n------\n"
        for name in ["clkload1/Y", "ena", "clkload9/X"]:
            report += f"{name} 0.001 0 -0.001 (VIOLATED)\n"
        self.assertEqual(disconnected(report, netlist, sdc), 2)
        for change in (".A(ena)", ".A(ck),.Y(other)"):
            with self.assertRaises(ValueError):
                disconnected(report, netlist.replace(".A(ck)", change, 1), sdc)
        for bad in [report.replace("clkload1/Y", "clkload1/X"), report.replace(" 0 ", " 0.0004 "),
                    report.replace("ena", "ck"), "setup (VIOLATED)\n" + report,
                    report + "clkload1/Y 0.001 0 -0.001 (VIOLATED)\n"]:
            with self.assertRaises(ValueError):
                disconnected(bad, netlist, sdc)

    def test_actual_and_required_width_agree_with_slack(self):
        passage = ("Check: sequential_clock_pulse_width\n"
                   " 0.4 required pulse width (high)\n"
                   " 9.25 actual pulse width\n"
                   " 8.85 slack (MET)\n")
        self.assertEqual(minimum_pulse(passage), ("high", 8.85))
        with self.assertRaises(ValueError):
            minimum_pulse(passage.replace("8.85", "9.05"))
        with self.assertRaises(ValueError):
            minimum_pulse(passage.replace("(MET)", "(VIOLATED)"))


class Sweep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read("sampling/shapes.json")
        cls.rows = cls.data["rows"]

    def test_coverage_and_sources(self):
        for file, expected in self.data["scripts"].items():
            self.assertEqual(hashlib.sha256((LAB / "sampling" / file).read_bytes()).hexdigest(), expected)
        self.assertCountEqual([(r["design"], r["request"], r["corner"].split("_")[1]) for r in self.rows],
                              itertools.product(["joined", "base", "reserve"], [40, 47, 48], ["slow", "typ", "fast"]))
        self.assertEqual(len({r["sha256"]["nl"] for r in self.rows}), 9)
        self.assertEqual(len({s["reports_sha256"] for r in self.rows for s in r["cases"]}), 45)
        for r in self.rows:
            q = r["request"]
            design = r["design"]
            record = {"joined": f"results/routed-{q}.json", "base": f"results/base-{q}.json",
                      "reserve": f"reserve/results/guard330-{q}.json" if q != 48 else "reserve/results/split-48.json"}
            old = read(record[design])
            self.assertEqual(old["nl_sha256"], r["sha256"]["nl"])
            self.assertEqual([case["high_pct"] for case in r["cases"]], [45, 50, 55] if design == "joined" else [50])
            for case in r["cases"]:
                self.assertEqual(case["minimum_capacitance"], case["unused_clock_outputs"] + 1)
                self.assertEqual(case["unused_enable"], 1)
                if design != "base":
                    self.assertEqual(case["unused_clock_outputs"], old["corners"]["unused_clock_outputs"])
                self.assertGreater(case["pulse_ns"], 0)
                self.assertGreater(case["setup_ns"], 0)
                self.assertGreater(case["hold_ns"], 0)
                if case["high_pct"] == 50 and design != "base":
                    ref = old["corners"][r["corner"]]
                    for field in ("setup_ns", "hold_ns"):
                        self.assertLess(abs(case[field] - ref[field]), 0.001)

    def test_each_row_uses_the_weakest_corner(self):
        page = (LAB.parents[1] / "docs/codex-experiment-2.md").read_text()
        block = page.split("### What if one half of the clock lasts longer?")[1].split("\n### ")[0]
        for q in (40, 47, 48):
            placements = [r for r in self.rows if r["design"] == "joined" and r["request"] == q]
            for high in (45, 50, 55):
                corners = [t for r in placements for t in r["cases"] if t["high_pct"] == high]
                self.assertEqual(len(corners), 3)
                setup, hold, pulse = [min(t[name] for t in corners)
                                      for name in ("setup_ns", "hold_ns", "pulse_ns")]
                self.assertGreaterEqual(setup, 0.50)
                self.assertGreaterEqual(hold, 0.15)
                sixth = min(t["timing"][6][5] for t in corners)
                least = min(p[5] for t in corners for p in t["timing"])
                line = (f"| {q}% | {high}% | {setup:+.6f} | {hold:+.6f} | {pulse:+.4f} | "
                        f"{sixth:,} | {least:,} |")
                self.assertEqual(block.count(line), 1)

    def test_every_unloaded_driver_is_counted_on_the_page(self):
        page = (LAB.parents[1] / "docs/codex-experiment-2.md").read_text()
        block = page.split("### Do the extra load checks flag any connected signals?")[1].split("\n### ")[0]
        for chip in ("base", "reserve", "joined"):
            amounts = []
            for q in (40, 47, 48):
                count, = {c["minimum_capacitance"] for r in self.rows
                          if r["design"] == chip and r["request"] == q for c in r["cases"]}
                amounts.append(count)
            self.assertIn("{}, {} and {} flags".format(*amounts), block)

    def test_each_bound_uses_both_edges(self):
        for group in self.rows:
            if group["design"] != "joined":
                continue
            q, corner = group["request"], group["corner"]
            old, = [r for r in read("sampling/results.json")["rows"]
                    if r["request"] == q and r["corner"] == corner]
            self.assertEqual(old["sha256"], group["sha256"])
            self.assertEqual(len(group["envelope"]), 16)
            for pin in range(16):
                inputs = []
                for case in group["cases"]:
                    self.assertEqual(len(case["timing"]), 16)
                    index, a, b, c, d, limit, states = case["timing"][pin]
                    self.assertEqual(index, pin)
                    measurement = ((a, b), (c, d), case["high_pct"])
                    self.assertEqual(limit, enclose([measurement])[2])
                    if case["high_pct"] == 50:
                        self.assertEqual(old["samples"][pin], [pin, a, b, c, d, limit])
                    self.assertGreater(states, 0)
                    inputs.append(measurement)
                index, limit, states = group["envelope"][pin]
                self.assertEqual((index, limit), (pin, enclose(inputs)[2]))
                self.assertGreater(states, 0)


if __name__ == "__main__":
    unittest.main()
