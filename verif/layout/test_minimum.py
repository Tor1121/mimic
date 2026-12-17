"""Check when register inputs may share a delay cell, including negative controls."""

from pathlib import Path
import subprocess
import unittest

from minimum import DELAY, group_receivers, short_paths
from repair import configuration, verify_buffers


BEFORE = """sg13cmos5l_nand2_1 comb (.A(a), .B(b), .Y(s));
sg13cmos5l_dfrbpq_1 _80_ (.D(s), .Q(q1), .CLK(clk));
sg13cmos5l_dfrbpq_1 _81_ (.D(s), .Q(q2), .CLK(clk));
sg13cmos5l_dfrbpq_1 _82_ (.D(s), .Q(q3), .CLK(clk));
"""


class HoldRepair(unittest.TestCase):
    def test_select_from_timing_paths(self):
        sample = """Startpoint: _1_ (rising edge-triggered flip-flop clocked by clk)
Endpoint: _80_ (rising edge-triggered flip-flop clocked by clk)
  0.1 0.1 0.1 ^ _80_/D (sg13cmos5l_dfrbpq_1)
  0.2 data arrival time
 -0.030 slack (VIOLATED)
"""
        edge = sample.replace("_80_", "_81_").replace("-0.030", "0.019").replace("VIOLATED", "MET")
        spare = edge.replace("_81_", "_82_").replace("0.019", "0.020")
        self.assertEqual(list(short_paths(sample + edge + spare)), [("_80_/D", True), ("_81_/D", False)])
        with self.assertRaisesRegex(ValueError, "register D"):
            list(short_paths(sample.replace("/D ", "/CLK ")))

    def test_shared_delays_reach_only_selected_data_pins(self):
        pins = ["_80_/D", "_81_/D"]
        delays = group_receivers(BEFORE, pins)
        self.assertEqual(delays, {"s": pins})
        update = BEFORE.replace(".D(s)", ".D(later)", 2)
        update += f"{DELAY} extra (.A(s), .X(later));"
        self.assertEqual(verify_buffers(BEFORE, update, ["s"], delays=delays), (4, 1))
        for wrong in (update.replace(".D(s)", ".D(later)"),
                      update.replace(".D(later)", ".D(s)", 1),
                      update.replace(DELAY, "sg13cmos5l_buf_4")):
            with self.assertRaises(ValueError):
                verify_buffers(BEFORE, wrong, ["s"], delays=delays)
        with self.assertRaises(ValueError):
            group_receivers(BEFORE, ["_79_/D"])

    def test_place_one_delay_near_two_inputs(self):
        script = """
source src/mimic_repair.tcl
set loads {{x/D 20 10 0} {y/D 60 40 0} {diode/A 50 50 1}}
puts [hold_branch $loads {x/D y/D}]
puts [llength [hold_branch $loads {unrelated/D}]]
puts [catch {hold_branch $loads {diode/A}}]
"""
        proc = subprocess.run(["tclsh"], input=script, capture_output=True, text=True,
                              check=True, cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(proc.stdout.splitlines(), ["{x/D y/D} 40.0 25.0", "0", "1"])

    def test_retain_the_constraint(self):
        config = '{"meta":{"substituting_steps":{}},"CLOCK_PERIOD":25,"CLOCK_UNCERTAINTY":0.25}'
        data = configuration(config, ["s"], delays={"s": ["_80_/D"]})
        self.assertEqual(data["MIMIC_HOLD_PINS"], ["_80_/D"])
        self.assertEqual(data["CLOCK_PERIOD"], 25)
        self.assertEqual(data["CLOCK_UNCERTAINTY"], .25)


if __name__ == "__main__":
    unittest.main()
