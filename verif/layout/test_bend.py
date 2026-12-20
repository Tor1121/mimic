"""A buffer pair should not send its signal all the way past the second buffer."""
from pathlib import Path
import subprocess
import unittest


class Turn(unittest.TestCase):
    def run_tcl(self, lines):
        script = "source src/mimic_repair.tcl\n" + lines
        run = subprocess.run(["tclsh"], cwd=Path(__file__).resolve().parents[2],
                             input=script, text=True, capture_output=True, check=True)
        self.assertEqual(run.stderr, "")
        return run.stdout.splitlines()

    def test_use_nearest_shortest_path(self):
        self.assertEqual(self.run_tcl("""
puts [land_inverter {0 80000} {1600000 202000} {500000 100000} 1000]
puts [land_inverter {2500 2100} {1800 300} {1000 1100} 1]
puts [land_inverter {1900 2200} {100 800} {1300 500} 1]
"""), ["500000 100000", "1800 1100", "1300 800"])

    def test_leave_small_turns_alone(self):
        self.assertEqual(self.run_tcl("""
puts [land_inverter {0 0} {850000 0} {500000 0} 1000]
puts [land_inverter {0 0} {500000 0} {1000000 0} 1000]
"""), ["", ""])
