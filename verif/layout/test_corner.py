"""The provisional timing step must record the setup that strength.py repeats."""

from pathlib import Path
import subprocess
import unittest


SCRIPT = Path(__file__).with_name("corner.tcl")


class CornerRecord(unittest.TestCase):
    def test_setup_and_constraints(self):
        stubs = """
set ::env(_CURRENT_CORNER_NAME) nom_slow
set ::env(_CURRENT_CORNER_LIBS) {/pdk/cells.lib /pdk/pads.lib}
set ::env(EXTRA_LIBS) {/pdk/memory.lib}
proc write_sdc {path} { puts "create_clock -period 20.8333 to $path" }
"""
        # 3.1.0.dev4 logs this line itself, before it sources the script.
        log = "+ define_corners nom_slow\n" + subprocess.run(
            ["tclsh"], input=stubs + SCRIPT.read_text(), capture_output=True,
            text=True, check=True).stdout
        setup, constraints = log.split("%OL_CREATE_REPORT resolved.sdc\n")
        kept = [line[2:] for line in setup.splitlines() if line.startswith(
            ("+ set_cmd_units ", "+ define_corners ", "+ read_liberty "))]
        self.assertEqual(kept, [
            "define_corners nom_slow",
            "set_cmd_units -time ns -capacitance pF -current mA -voltage V "
            "-resistance kOhm -distance um",
            "read_liberty -corner nom_slow /pdk/cells.lib",
            "read_liberty -corner nom_slow /pdk/pads.lib",
            "read_liberty -corner nom_slow /pdk/memory.lib",
        ])
        self.assertEqual(constraints, "create_clock -period 20.8333 to /dev/stdout\n"
                                      "%OL_END_REPORT\n")


if __name__ == "__main__":
    unittest.main()
