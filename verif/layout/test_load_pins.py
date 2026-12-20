"""Preserve the identity of pins in Verilog generate blocks through Tcl."""
from pathlib import Path
import subprocess
import unittest


class InsertLoads(unittest.TestCase):
    def test_pin_objects_survive_a_second_list_parse(self):
        # Model the two relevant interfaces. OpenDB escapes brackets. An
        # additional round of escaping on a list of names loses that spelling.
        script = r"""
source src/mimic_repair.tcl
namespace eval sta {
    proc find_pin {name} {
        if {$name eq {sm\[1\].word\[9\].bit\[2\]/D}} {return pin7}
        if {$name eq {diode/A}} {return pin8}
        if {$name eq {alias/D}} {return pin9}
        return NULL
    }
}
proc get_full_name {pin} {
    return [dict get {pin7 {sm[1].word[9].bit[2]/D} pin8 diode/A pin9 other/D} $pin]
}
set names [list {sm\[1\].word\[9\].bit\[2\]/D} diode/A]
set loads [load_pin_objects $names]
puts $loads
puts [catch {load_pin_objects {unknown/D}}]
puts [catch {load_pin_objects {alias/D}}]
"""
        result = subprocess.run(["tclsh"], cwd=Path(__file__).resolve().parents[2],
                                input=script, text=True, capture_output=True, check=True)
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.stdout.splitlines(), ["pin7 pin8", "1", "1"])
