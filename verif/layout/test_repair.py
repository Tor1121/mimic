"""Exercise the net-splitting policy with tclsh, without an OpenROAD database."""

import json
from pathlib import Path
import subprocess
import unittest

from repair import configuration, verify_buffers


ROOT = Path(__file__).resolve().parents[2]


def branch(loads):
    args = " ".join(f"{{p{i} {x} {y} {int(d)}}}" for i, (x, y, d) in enumerate(loads))
    tcl = f"""
source src/mimic_repair.tcl
if {{[catch {{choose_branch 0 0 {{{args}}}}} answer]}} {{
    puts stderr $answer
    exit 1
}}
lassign $answer pins x y
puts [join $pins ,]
puts "$x $y"
"""
    out = subprocess.run(["tclsh"], cwd=ROOT, input=tcl, text=True, capture_output=True)
    if out.returncode:
        raise ValueError(out.stderr)
    pins, xy = out.stdout.splitlines()
    return pins.split(","), tuple(map(float, xy.split()))


class BufferPolicy(unittest.TestCase):
    def test_keep_limits_and_antenna_repair(self):
        old = '{"meta":{"substituting_steps":{"+A":"B"}},"CLOCK_PERIOD":25}'
        cfg = configuration(old, ["foo[0]", "bar"])
        self.assertEqual(cfg.pop("MIMIC_REPAIR_NETS"), ["foo[0]", "bar"])
        self.assertEqual(cfg.pop("MIMIC_REPAIR_SIZES"), [])
        self.assertEqual(cfg.pop("MIMIC_HOLD_PINS"), [])
        steps = cfg["meta"]["substituting_steps"]
        self.assertEqual(steps.pop("-OpenROAD.DetailedRouting"), "Mimic.SplitLongNets")
        self.assertEqual(cfg, json.loads(old))
        with self.assertRaises(ValueError):
            configuration(old, [])

    def test_local_receive_stays_on_driver(self):
        self.assertEqual(branch([(20, 0, False), (800, 60, False)]), (["p1"], (400, 30)))

    def test_additional_antenna_pins(self):
        # A distance-only split of three receivers and six farther diodes
        # used to drive a branch consisting entirely of diodes.
        loads = [(380, 1, False), (382, 3, False), (377, 2, False)] + [(400, 1, True)] * 6
        new, _ = branch(loads)
        self.assertIn("p1", new)
        self.assertEqual(len(new), 5)
        for n in range(9, 16):
            new, _ = branch([(n, 1, False)] + [(n+4, 0, True)] * (n-1))
            self.assertIn("p0", new)
            self.assertLessEqual(len(new), 8)
            self.assertLessEqual(n - len(new) + 1, 8)

    def test_trace_branch_back_to_driver(self):
        before = """sg13cmos5l_buf_1 drv (.A(a), .X(b));
sg13cmos5l_inv_1 load (.A(b), .Y(c));
sg13cmos5l_antennanp d (.A(b));
"""
        extra = "sg13cmos5l_buf_4 bridge (.A(b), .X(branch));"
        after = before.replace(".A(b)", ".A(branch)") + extra
        verify_buffers(before, after, ["b"])
        with self.assertRaisesRegex(ValueError, "Connection"):
            verify_buffers(before, after.replace(".Y(c)", ".Y(wrong)"), ["b"])
        with self.assertRaisesRegex(ValueError, "logic load"):
            verify_buffers(before, after.replace("load (.A(branch)", "load (.A(b)"), ["b"])

    def test_only_nets_to_output_pins_may_leave_the_chip(self):
        tcl = (ROOT / "src/mimic_repair.tcl").read_text().partition("if {[llength [info commands read_db]]}")[0]
        tcl += """
proc port {kind what} { return $kind }
proc net {kinds what} { set r {}; foreach k $kinds { lappend r [list port $k] }; return $r }
namespace eval :: { proc unknown {args} { set f [lindex $args 0]; uplevel 1 [list {*}$f {*}[lrange $args 1 end]] } }
foreach kinds {{} OUTPUT {OUTPUT OUTPUT} INPUT {OUTPUT INPUT} INOUT} { puts [only_output_ports [list net $kinds]] }
foreach kinds {{} OUTPUT INPUT {INPUT INPUT} {OUTPUT INPUT} INOUT} { puts [input_wire [list net $kinds]] }
"""
        out = subprocess.run(["tclsh"], cwd=ROOT, input=tcl, text=True, capture_output=True)
        self.assertEqual(out.stdout.split(), ["1", "1", "1", "0", "0", "0"] + ["0", "0", "1", "0", "0", "0"], out.stderr)

    def test_unsupported_loads(self):
        with self.assertRaisesRegex(ValueError, "receiver"):
            branch([(1, 1, True)] * 9)
        with self.assertRaisesRegex(ValueError, "one buffer"):
            branch([(1, 1, False)] * 16)
