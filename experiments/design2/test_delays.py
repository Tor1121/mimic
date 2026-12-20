"""Reject a missed port transition, wire delay or memory output in the timing replay."""
from pathlib import Path
import tempfile
import unittest

from delays import annotation, compare, memory, transitions


class Delays(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.d = Path(self.temp.name)

    def test_readback_and_both_delays(self):
        (self.d / "trial.sdf").write_text(
            "  (INSTANCE cell)\n"
            "    (IOPATH A Y (0.011:0.02:0.03) (0.023:0.03:0.04))\n"
            "    (INTERCONNECT cell.Y next.A (0.137:0.143:0.149) (0.079:0.089:0.099))\n")
        good = ("SDF INFO: trial.sdf:3: Created a vpiInterModPath\n"
                "SDF INFO: trial.sdf:3: Putting delay: 0.137 for index 0\n"
                "SDF INFO: trial.sdf:3: Putting delay: 0.079 for index 1\nAUDIT_DONE\n")
        log = self.d / "run.log"
        paths = self.d / "paths.txt"
        paths.write_text("cell A Y 10 20\n")
        log.write_text(good)
        self.assertEqual(annotation.inspect(self.d, "fast")["wire_delays"], 1)
        for bad in (good.replace("0.079", "0.080"), good.replace("Created", "Skipped"),
                    good.replace("AUDIT_DONE", ""), good + "SDF ERROR\n"):
            log.write_text(bad)
            with self.assertRaises(AssertionError):
                annotation.inspect(self.d, "fast")
        log.write_text(good)
        paths.write_text("cell A Y 10 30\n")
        with self.assertRaises(AssertionError):
            annotation.inspect(self.d, "fast")
        paths.write_text("cell A Y 30 40\n")
        log.write_text(good.replace("0.137", "0.149").replace("0.079", "0.099"))
        self.assertEqual(annotation.inspect(self.d, "slow")["paths_checked"], 1)

    def test_narrow_pulse_between_samples(self):
        other = self.d / "other"
        other.mkdir()
        start = transitions.HALF * 17
        zero = "0" * 24
        data = "0" * 15 + "1" + "0" * 8
        enabled = "0" * 23 + "1"
        both = data[:-1] + "1"
        leading = [f"o 0 {zero}", f"h {start-5000} 100000001"]
        expected = [f"o {start} {both}"]
        routed = [f"o {start+95} {enabled}", f"o {start+217} {both}"]
        (self.d / "ports.log").write_text("\n".join(leading + expected))
        path = other / "ports.log"
        path.write_text("\n".join(leading + routed))
        actual = transitions.inspect(self.d, other)
        self.assertEqual(actual["max_skew_ps"], 122)
        self.assertEqual(actual["largest_enable_lead_ps"], 122)
        self.assertEqual(actual["enables_before_data"], 1)

        # The output looks right at both sample instants even with this glitch.
        pulse = [f"o {start+330} {enabled}", f"o {start+340} {both}"]
        path.write_text("\n".join(leading + routed + pulse))
        with self.assertRaisesRegex(ValueError, "Output change"):
            transitions.inspect(self.d, other)

    def test_sram_and_unused_clock(self):
        netlist = self.d / "cells.v"
        source = (" sg13cmos5l_tielo low1 (.L_LO(a));\n"
                  " sg13cmos5l_tielo low2 (.L_LO(b));\n"
                  " ram r (.A_BIST_CLK(a), .A_BIST_EN(b));\n")
        netlist.write_text(source)
        (self.d / "paths.txt").write_text("r A_CLK A_DOUT 190 180\nr A_BIST_CLK A_DOUT 1000 1000\n")
        paths = [f"INTERCONNECT with port1 = r.A_DOUT index = {bit},\n" for bit in range(16)]
        log = self.d / "run.log"
        log.write_text("".join(paths))
        self.assertEqual(memory.inspect(self.d, netlist)["memory_output_bits"], 16)
        log.write_text("".join(paths[:-1] + [paths[0]]))
        with self.assertRaisesRegex(ValueError, "Missing"):
            memory.inspect(self.d, netlist)
        log.write_text("".join(paths))
        netlist.write_text(source.replace(".L_LO(b)", ".L_LO(c)"))
        with self.assertRaisesRegex(ValueError, "test input"):
            memory.inspect(self.d, netlist)

    def test_one_clock_with_wrong_enable(self):
        # The first rise after release is at 17 half cycles.
        xml = '<testsuite><testcase classname="timed_pins" name="change_bus"/></testsuite>'
        other = self.d / "other"
        other.mkdir()
        half = compare.HALF
        lines = ["h 0 000000001", "o 0 " + "0" * 24]
        lines += [f"r {half*(2*i+1)} 0 " + "0" * 24 for i in range(8)]
        lines.append(f"h {17*half-5000} 100000001")
        for folder, last in ((self.d, "0"), (other, "1")):
            (folder / "results.xml").write_text(xml)
            value = "0" * 23 + last
            tail = [f"o {17*half-1} {value}", f"r {17*half} 1 {value}"]
            (folder / "ports.log").write_text("\n".join(lines + tail) + "\n")
        with self.assertRaisesRegex(ValueError, "First differing record"):
            compare.compare(self.d, other)


if __name__ == "__main__":
    unittest.main()
