"""Keep a second group of paths from failing when the wires move."""
from pathlib import Path
import subprocess
from unittest import TestCase


# The first path cannot be improved. Sizing _3_ hurts it. Sizing _4_
# helps a competing path even though the global slack stays the same.
GRAPH = r"""
proc find_timing_paths {args} {
    if {[lindex $args 3] eq "1"} {return p}
    return {p q r}
}
array set slack {p 0.01 q 0.03 r 1.7}
proc get_property {obj key} {
    switch -- $key {
        slack {return $::slack($obj)}
        points {return [dict get {p {clkbuf1/X _1_/D} q {_3_/Y _4_/Y} r {_5_/X}} $obj]}
        pin - full_name {return $obj}
        ref_name {return sg13cmos5l_nand2_1}
        slew_max_rise - slew_max_fall {return 0.4}
        slack_max {return $::slack(q)}
        default {error "unexpected property $key"}
    }
}
proc get_cells {name} {return $name}
proc get_pins {pin} {return $pin}
proc get_lib_cells {args} {return yes}
proc replace_cell {inst cell} {
    set up [string match *_2 $cell]
    if {$inst eq "_3_"} {set ::slack(p) [expr {$up ? -0.4 : 0.01}]}
    set ::slack(q) [expr {$up ? 1.1 : 0.03}]
    puts "size $inst $cell"
}
"""


def exercise(command):
    source = Path(__file__).with_name("follow.tcl").read_text()
    run = subprocess.run(["tclsh"], text=True, capture_output=True, check=True,
                         input=source + GRAPH + command + "\n")
    if run.stderr:
        raise AssertionError(run.stderr)
    return run.stdout.splitlines()


class Margin(TestCase):
    def test_improve_nearby_path_and_roll_back_harm(self):
        self.assertEqual(exercise("balance_paths [follow_paths {}]"), [
            "size _3_ sg13cmos5l_nand2_2", "size _3_ sg13cmos5l_nand2_1",
            "size _4_ sg13cmos5l_nand2_2", "Follow _4_ sg13cmos5l_nand2_1 sg13cmos5l_nand2_2"])

    def test_no_repeat_or_distant_paths(self):
        self.assertEqual(exercise("balance_paths [follow_paths {_3_ _4_}]"), [])
        self.assertEqual(exercise("set slack(p) 1.3\nset slack(q) 1.5\nbalance_paths {}"), [])
