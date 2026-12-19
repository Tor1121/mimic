"""Link the combined Ethernet demonstration to its source and replay."""
import hashlib
import json
import unittest

from prepare import HERE, OPTIONS


class Exchange(unittest.TestCase):
    def test_combined_frames(self):
        root = HERE / "ethernet48"
        record = json.loads((root / "checks.json").read_text())
        files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in root.iterdir() if p.suffix in (".py", ".pio")}
        self.assertEqual(record["files_sha256"], files)
        self.assertEqual(record["src"], OPTIONS["rxfast"]["source"])
        self.assertEqual(record["rtl_pins"], "exchange_pins.loop_back_ethernet")
        self.assertEqual(record["differences"], 0)
        clocks = record["clocks"]
        self.assertEqual(len(clocks), 8)
        self.assertGreater(clocks["check_timing.py::test_default_link_pulse"], 768000)
        self.assertEqual(sum(clocks.values()), 1427137)
        page = (HERE.parents[1] / "docs/codex-experiment-2.md").read_text()
        self.assertIn(f"{sum(clocks.values()):,} clocks", page)
