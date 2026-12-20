"""Reject altered pin intervals, overlong SPI handovers and missing cases."""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "sw"))
from pin_replay import episode as e


def word(pins=0, flags=0, addr=0, data=0):
    return e.WORD.pack(pins, 0, flags, addr, data, 0, 0)


ENABLE = word(flags=2, data=1)


class PinReplay(unittest.TestCase):
    def test_enable_at_the_physical_write(self):
        # Five bytes, eight SCK edges per byte, eight clocks per bit.
        clocks = list(e.serial(ENABLE + word(3) + word(flags=12, addr=e.R.FSTAT) + word()))
        self.assertEqual(len(clocks), 322)
        self.assertEqual([i for i, item in enumerate(clocks) if item[2] is not None], [320])
        self.assertEqual(clocks[320][2:], (("w", e.R.CTRL, 1), (0, 0)))
        self.assertEqual(clocks[321][0], e.IDLE | 3)
        self.assertTrue(all(item[-1] is None for item in clocks[:320]))
        self.assertEqual(clocks[319][0] & e.HOST, 0x200)

    def test_read_and_narrow_write(self):
        raw = word(flags=12, addr=e.R.FSTAT) + word(flags=2, addr=e.R.IMEM_DATA, data=0x1234) + ENABLE
        stream = list(e.serial(raw, gap=2))
        self.assertEqual([(i, v[2]) for i, v in enumerate(stream) if v[2]], [
            (72, ("r", e.R.FSTAT)), (520, ("w", e.R.IMEM_DATA, 0x12341234)),
            (850, ("w", e.R.CTRL, 1))])

    def test_wide_and_fast_write(self):
        # The command is always serial. The following byte takes two SPI bits.
        wide = list(e.packet(bytes([0x80, 0x93]), True))
        self.assertEqual(len(wide), 80)
        self.assertEqual(wide[64:68], [9 << 10] * 4)
        self.assertEqual(wide[72:76], [3 << 10] * 4)
        raw = word(flags=2, addr=e.R.SYSCFG, data=16) + ENABLE
        self.assertEqual(len(list(e.serial(raw))), 328 + 319 + 1)

    def test_reject_a_second_rise_and_an_unseen_output(self):
        with self.assertRaisesRegex(e.Unsupported, "too many clock"):
            list(e.serial(ENABLE + word(0x200) + word() + word(0x200), lend=True))
        with self.assertRaisesRegex(e.Unsupported, "no observable"):
            e.exercise(ENABLE)
        with self.assertRaisesRegex(e.Unsupported, "no enable"):
            list(e.commands(word()))

    def test_manifest(self):
        cases = json.loads((HERE / "pin_replay/manifest.json").read_bytes())
        self.assertEqual(len(cases), 67)
        for key in ("case", "stream_sha256", "vectors_sha256"):
            self.assertEqual(len({row[key] for row in cases}), len(cases))
        self.assertEqual(sum(row["clocks"] for row in cases), 3178560)
        self.assertEqual(sum(row["measured"] for row in cases), 605456)
        self.assertEqual(sum(bool(row.get("gap")) for row in cases), 10)
        self.assertEqual(sum(row.get("lend", False) for row in cases), 3)
        for row in cases:
            self.assertGreater(row["clocks"], row["measured"])
            self.assertGreater(row["changes"] + row["directions"], 0)


if __name__ == "__main__":
    unittest.main()
