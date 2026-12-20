"""Add a hold delay to a data path, never to its clock or to the SRAM."""
from pathlib import Path
import subprocess
import unittest

from minimum import DELAY, group_receivers, short_paths
from repair import verify_buffers


SRAM = """Startpoint: _15_ (rising edge-triggered flip-flop clocked by clk)
Endpoint: mem (rising edge-triggered flip-flop clocked by clk)
   0.03 0.01 1.01 ^ hold25/A (sg13cmos5l_dlygate4sd3_1)
 1 0.01 0.05 0.21 1.22 ^ hold25/X (sg13cmos5l_dlygate4sd3_1)
   n (net)
   0.07 0.01 1.23 ^ mem/A_ADDR[3] (RM_IHPSG13_1P_1024x16_c2_bm_bist)
   1.23 data arrival time
  -0.058 slack (VIOLATED)
"""
ENABLE = """Startpoint: _23_ (rising edge-triggered flip-flop clocked by clk)
Endpoint: mem[1].gate
          (rising clock gating-check end-point clocked by clk)
  0.01 0.02 1.23 v mem[1].gate/GATE (sg13cmos5l_lgcp_1)
  1.23 data arrival time
 -0.108 slack (VIOLATED)
"""
BEFORE = r"""
sg13cmos5l_dlygate4sd3_1 hold25 (.A(addr), .X(n));
sg13cmos5l_lgcp_1 \mem[1].gate (.GATE(en), .CLK(clk), .GCLK(out));
"""


class ShortInputs(unittest.TestCase):
    def test_only_delay_single_load_memory_data_and_address_paths(self):
        for pin in ("A_ADDR[3]", "A_DIN[11]"):
            self.assertEqual(list(short_paths(SRAM.replace("A_ADDR[3]", pin))), [("hold25/A", True)])
        for bad in (SRAM.replace("A_ADDR[3]", "A_CLK"), SRAM.replace(" 1 0.01", " 2 0.01"),
                    SRAM.replace("hold25/X", "hold27/X"), SRAM.replace("mem/A_", "other/A_"),
                    SRAM.replace("A_ADDR[3]", "A_ADDR[10]"),
                    SRAM.replace("A_ADDR[3]", "A_DIN[16]")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                list(short_paths(bad))

    def test_gate_enable_only(self):
        self.assertEqual(list(short_paths(ENABLE)), [("mem[1].gate/GATE", True)])
        for bad in (ENABLE.replace("/GATE", "/CLK"), ENABLE.replace("lgcp", "dfrbpq"),
                    ENABLE.replace("gating-check", "recovery")):
            with self.assertRaises(ValueError):
                list(short_paths(bad))

    def test_recheck_pin_types_and_all_connections(self):
        pins = [p for p, _ in short_paths(SRAM + ENABLE)]
        groups = group_receivers(BEFORE, pins)
        self.assertEqual(groups, {"addr": ["hold25/A"], "en": ["mem[1].gate/GATE"]})
        for bad in (BEFORE.replace(DELAY, "sg13cmos5l_inv_1"),
                    BEFORE.replace("lgcp", "nand2")):
            with self.assertRaises(ValueError):
                group_receivers(bad, pins)
        after = BEFORE.replace(".A(addr)", ".A(a1)").replace(".GATE(en)", ".GATE(e1)")
        after += f"{DELAY} d1 (.A(addr), .X(a1));\n{DELAY} d2 (.A(en), .X(e1));"
        self.assertEqual(verify_buffers(BEFORE, after, list(groups), delays=groups), (2, 2))
        with self.assertRaises(ValueError):
            verify_buffers(BEFORE, after.replace(".CLK(clk)", ".CLK(e1)"), list(groups), delays=groups)

    def test_gate_escape_and_reject_clock_in_tcl(self):
        script = r"""
source src/mimic_repair.tcl
set loads {{mem\[1\].gate/GATE 20 10 0} {hold25/A 60 20 0} {gate/CLK 20 10 0}}
puts [lrange [hold_branch $loads {{mem[1].gate/GATE}}] 1 end]
puts [lrange [hold_branch $loads {hold25/A}] 1 end]
puts [catch {hold_branch $loads {gate/CLK}}]
puts [catch {hold_branch {{other/A 20 10 0}} {other/A}}]
"""
        run = subprocess.run(["tclsh"], input=script, text=True, capture_output=True,
                             check=True, cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(run.stderr, "")
        self.assertEqual(run.stdout.splitlines(), ["20.0 10.0", "60.0 20.0", "1", "1"])
