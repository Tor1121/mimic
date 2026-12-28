"""Use two competing paths to check the sizing policy without a layout."""

from pathlib import Path
import subprocess
import unittest

from strength import follow_changes


SCRIPT = Path(__file__).with_name("follow.tcl")

# In the fake timing graph _1_ and _2_ start with the same delay.
# Changing _3_ improves its path at the expense of a shared load.
GRAPH = r"""
array set margin {_1_ -0.2 _2_ -0.2 _3_ -0.2}
array set drive {_1_ 1 _2_ 1 _3_ 1}
proc find_timing_paths {args} {
    if {$::margin(_1_) <= $::margin(_2_)} { return path1 }
    return path2
}
proc get_pins {pin} { return $pin }
proc get_cells {name} { return $name }
proc get_lib_cells {args} { return gate }
proc get_property {obj prop} {
    set name [lindex [split $obj /] 0]
    switch -- $prop {
        slack { return [expr {min($::margin(_1_), $::margin(_2_))}] }
        points {
            if {$obj eq "path1"} { return {clkbuf0/X _3_/Y _1_/Y _4_/D} }
            return {_2_/X}
        }
        pin - full_name { return $obj }
        ref_name { return "sg13cmos5l_and2_$::drive($name)" }
        slew_max_rise { return 0.3 }
        slew_max_fall { return [expr {$name eq "_3_" ? 0.9 : 0.4}] }
        slack_max { return $::margin($name) }
        default { error "Unexpected property $prop" }
    }
}
proc replace_cell {name master} {
    puts "Try $name $master"
    set new [string index $master end]
    set ::drive($name) $new
    set ::margin($name) [expr {$new == 2 ? 1.0 : -0.2}]
    if {$name eq "_3_"} { set ::margin(_2_) [expr {$new == 2 ? -0.4 : -0.2}] }
}
"""


def simulate(command):
    proc = subprocess.run(["tclsh"], input=SCRIPT.read_text() + GRAPH + command + "\n",
                          capture_output=True, text=True, check=True)
    if proc.stderr:
        raise AssertionError(proc.stderr)
    return proc.stdout.splitlines()


class CompetingPaths(unittest.TestCase):
    def test_rollback_then_follow_the_new_path(self):
        self.assertEqual(simulate("follow_paths {}"), [
            "Try _3_ sg13cmos5l_and2_2", "Try _3_ sg13cmos5l_and2_1",
            "Try _1_ sg13cmos5l_and2_2", "Follow _1_ sg13cmos5l_and2_1 sg13cmos5l_and2_2",
            "Try _2_ sg13cmos5l_and2_2", "Follow _2_ sg13cmos5l_and2_1 sg13cmos5l_and2_2",
        ])

    def test_stop_if_timing_already_passes_or_gates_already_changed(self):
        self.assertEqual(simulate("set margin(_1_) 0.51\nset margin(_2_) 0.5\nfollow_paths {}"), [])
        self.assertTrue(simulate("set margin(_1_) 0.51\nset margin(_2_) 0.49\nfollow_paths {}"))
        self.assertEqual(simulate("follow_paths {_1_ _3_}"), [])

    def test_check_every_new_size_against_the_input_netlist(self):
        old, new = "sg13cmos5l_or2_1", "sg13cmos5l_or2_2"
        netlist = f"{old} _6_ (.A(a), .B(b), .X(c));"
        line = f"Follow _6_ {old} {new}\n"
        self.assertEqual(follow_changes(line, netlist, {}), {"_6_": (old, new)})
        for bad in (line + line, line.replace("_6_", "_7_"), line.replace("or2", "and2"),
                    line.replace(new, "sg13cmos5l_or2_8")):
            with self.assertRaises(ValueError):
                follow_changes(bad, netlist, {})
        with self.assertRaises(ValueError):
            follow_changes(line, netlist, {"_6_": (old, new)})


if __name__ == "__main__":
    unittest.main()
