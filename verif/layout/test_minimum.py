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
        edge = sample.replace("_80_", "_81_").replace("-0.030", "0.119").replace("VIOLATED", "MET")
        spare = edge.replace("_81_", "_82_").replace("0.119", "0.120")
        self.assertEqual(list(short_paths(sample + edge + spare)), [("_80_/D", True), ("_81_/D", False)])
        with self.assertRaisesRegex(ValueError, "register D"):
            list(short_paths(sample.replace("/D ", "/CLK ")))

    def test_a_latch_and_the_memory_can_be_the_endpoint(self):
        path = """Startpoint: _1_ (rising edge-triggered flip-flop clocked by clk)
Endpoint: %s (positive level-sensitive latch clocked by clk)
  0.1 0.1 0.1 ^ _9_/X (sg13cmos5l_buf_1)
  0.1 0.1 0.1 ^ %s/%s (%s)
  0.2 data arrival time
 -0.030 slack (VIOLATED)
"""
        latch = "u_core.g_sm[0].u_latch"
        sram = "u_core.u_store.u_sram", "A_DIN[3]", "RM_IHPSG13_1P_1024x16_c2_bm_bist"
        self.assertEqual(list(short_paths(path % (latch, latch, "D", "sg13cmos5l_dlhrq_1"))),
                         [(latch + "/D", True)])
        self.assertEqual(list(short_paths(path % (sram[0], *sram))), [("/".join(sram[:2]), True)])
        # The enable of a FIFO word's clock gate was the shortest path of one
        # build (run 51910762425). Its clock pin may never wait.
        gate = "u_core.g_sm[1].u_fifo.g_word[6].u_gate"
        self.assertEqual(list(short_paths(path % (gate, gate, "GATE", "sg13cmos5l_lgcp_1"))), [(gate + "/GATE", True)])
        with self.assertRaises(ValueError):
            list(short_paths(path % (gate, gate, "CLK", "sg13cmos5l_lgcp_1")))
        for wrong in ((latch, latch, "GATE", "sg13cmos5l_dlhrq_1"), (sram[0], sram[0], "A_CLK", sram[2]),
                      (latch, "_7_", "D", "sg13cmos5l_dlhrq_1")):
            with self.assertRaises(ValueError):
                list(short_paths(path % wrong))
        netlist = r"""sg13cmos5l_dlhrq_1 \u_core.g_sm[0].u_latch (.D(\d[1] ), .GATE(g), .Q(q));
RM_IHPSG13_1P_1024x16_c2_bm_bist \u_core.u_store.u_sram (.A_CLK(clk), .A_DIN({a, b, c, e}));
"""
        self.assertEqual(group_receivers(netlist, [latch + "/D", "/".join(sram[:2])]),
                         {"a": ["/".join(sram[:2])], "d[1]": [latch + "/D"]})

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
