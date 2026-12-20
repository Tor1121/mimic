"""Exercise an SRAM input that needs a buffer, including its branch diode."""
from pathlib import Path
import subprocess
import unittest

from electrical import connections, failures
from repair import verify_buffers


CELL = "RM_IHPSG13_1P_1024x16_c2_bm_bist"
ADDR = "{a9, a8, slow, a6, a5, a4, a3, a2, a1, a0}"
BEFORE = f"""{CELL} \\path.ram (.A_ADDR({ADDR}), .A_CLK(clk));
sg13cmos5l_antennanp diode (.A(slow));
sg13cmos5l_dlygate4sd3_1 hold1 (.A(source), .X(slow));
"""


class MemoryBus(unittest.TestCase):
    def test_slew_report_indexes_the_port_from_the_right(self):
        hit, = failures("""
max slew
path.ram/A_ADDR[7] 0.5952 0.718514 -0.123314 (VIOLATED)
""")
        pins, diodes = connections(BEFORE)
        self.assertEqual(pins[hit[1]], "slow")
        self.assertEqual(pins["path.ram/A_ADDR[9]"], "a9")
        self.assertEqual(pins["path.ram/A_ADDR[0]"], "a0")
        self.assertEqual(diodes["slow"], 1)

    def test_verify_the_buffer_and_every_other_bit(self):
        after = BEFORE.replace(ADDR, ADDR.replace("slow", "branch"))
        after += "sg13cmos5l_buf_4 bridge (.A(slow), .X(branch));\n"
        self.assertEqual(verify_buffers(BEFORE, after, ["slow"]), (3, 1))
        for bad in (after.replace("a1, a0", "a0, a1"),
                    after.replace("a8, branch", "branch, a8")):
            with self.assertRaisesRegex(ValueError, "Connection changed"):
                verify_buffers(BEFORE, bad, ["slow"])

    def test_width_and_escape(self):
        for width in (16, 32):
            cell = CELL.replace("x16", f"x{width}")
            signals = ", ".join(f"\\q.v[{k}] " for k in reversed(range(width)))
            pins, _ = connections(f"{cell} m (.A_DIN({{{signals}}}));")
            for i in range(width):
                self.assertEqual(pins[f"m/A_DIN[{i}]"], f"q.v[{i}]")
        for bad in ("{a, b}", "{a, {b, c}}", "some_vector"):
            with self.assertRaises(ValueError):
                connections(BEFORE.replace(ADDR, bad))

    def test_only_a_located_functional_input_can_be_buffered(self):
        script = r"""
source src/mimic_repair.tcl
proc term {method} {
    return [dict get {getAvgXY {1 40500 339500} getIoType INPUT getSigType SIGNAL} $method]
}
proc bad {method} {if {$method eq "getAvgXY"} {return {0 0 0}};return [term $method]}
set cell RM_IHPSG13_1P_1024x16_c2_bm_bist
puts [memory_load $cell {A_ADDR[7]} term]
foreach port {A_CLK A_DLY A_BIST_EN A_BIST_ADDR[2] A_DOUT[7] A_ADDR[10] A_DIN[16]} {
    puts [catch {memory_load $cell $port term}]
}
puts [catch {memory_load $cell A_REN bad}]
puts [catch {memory_load OTHER A_REN term}]
"""
        lines = subprocess.check_output(["tclsh"], input=script, text=True,
                                        cwd=Path(__file__).resolve().parents[2]).splitlines()
        self.assertEqual(lines, ["40500 339500"] + ["1"] * 9)
