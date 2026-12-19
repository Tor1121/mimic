"""Tie the no-host burst to each of its two receivers and check word boundaries."""
import hashlib
import json
import sys
import unittest
from unittest.mock import patch

from prepare import HERE, OPTIONS, REPO, SOURCE

with patch.object(sys, "path", [str(REPO / "sw"), str(HERE), *sys.path]):
    from burst.burst import Frame, decode


class BurstRecords(unittest.TestCase):
    def test_every_partial_word(self):
        # Fill the simulated shift register bit by bit, independently
        # of decode(). Empty tails and a single excess bit matter too.
        capture = []
        expected = []
        body = bytes(range(64))
        for n in range(514):
            bits = [(body[i // 8] >> (i % 8)) & 1 for i in range(min(n, 512))]
            if n > 512:
                bits.append(1)
            reg = 0
            for i, bit in enumerate(bits, 1):
                reg = (reg >> 1) | (bit << 15)
                if i % 16 == 0:
                    capture.append(reg)
                    reg = 0
            capture.extend([reg, ((512 - n) & 0x3fff) * 4 + 3])
            expected.append(Frame(body[:n // 8], n == 512, n > 512))
        self.assertEqual(decode(capture, len(expected), 64), expected)

    def test_recorded_exchanges(self):
        demo = HERE / "burst"
        record = json.loads((demo / "checks.json").read_text())
        files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in demo.iterdir() if p.suffix in (".py", ".pio")}
        self.assertEqual(record["files_sha256"], files)
        page = (REPO / "docs/codex-experiment-2.md").read_text()
        for rate, source in (("40", SOURCE), ("48", OPTIONS["rxfast"]["source"])):
            row = record[rate]
            self.assertEqual(row["src"], source)
            self.assertEqual(row["pin_test"], "burst_pins.receive_without_host")
            self.assertEqual(row["differences"], 0)
            self.assertEqual(len(row["clocks"]), 6)
            self.assertIn(f'{sum(row["clocks"].values()):,} clocks', page)
            self.assertGreater(row["clocks"]["exercise.py::test_thirty_in_a_row"], 80000)
        demo48 = json.loads((HERE / "ethernet48/checks.json").read_text())
        self.assertEqual(record["48"]["binary_sha256"], demo48["binary_sha256"])
        self.assertNotEqual(record["40"]["binary_sha256"], record["48"]["binary_sha256"])
