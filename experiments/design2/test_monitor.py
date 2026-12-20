"""Tie the four-line recording to the proved checker and both replay binaries."""
import json
from pathlib import Path
import unittest

from test_line_crc import digest, record
from test_parallel import record as parallel


class MonitorTests(unittest.TestCase):
    def test_same_program_on_four_machines(self):
        path = Path(__file__).resolve().parent / "monitor"
        info = json.loads((path / "results.json").read_bytes())
        two = record()
        self.assertEqual(info["circuits"], two["circuits"])
        self.assertEqual(info["base"], two["base"])
        for file in ("twolines.py", "second.pio", "check_both.py"):
            self.assertEqual(info["files"][file], two["files"][file])
        for file in ("monitors.py", "watch_lines.py"):
            self.assertEqual(info["files"][file], digest(path / file))
        row = info["replay"]
        self.assertEqual((row["cases"], row["chips"], row["clocks"]), (6, 5, 339720))
        for sm in range(4):
            self.assertEqual(two["proof"]["both"]["divider"][f"crc{sm}"], "pass")

    def test_pins(self):
        path = Path(__file__).resolve().parent / "monitor"
        pins = json.loads((path / "pins.json").read_bytes())
        self.assertEqual(pins["test_sha256"], digest(path / "monitor_pins.py"))
        self.assertEqual(pins["period_ps"], 20834)
        self.assertEqual(len(pins["tests"]), 4)
        for row, ref in zip(pins["tests"], parallel()["pins"], strict=True):
            self.assertEqual(row, dict(ref, end_ps=3_395_864_081))


if __name__ == "__main__":
    unittest.main()
