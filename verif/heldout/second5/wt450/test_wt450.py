"""Pytest-discoverable tests. All stimuli are constructed locally from fields."""

import hashlib
import importlib.util
import itertools
from pathlib import Path
import unittest

from mimic.sim import Sim

_spec = importlib.util.spec_from_file_location("wt450_driver", Path(__file__).with_name("driver.py"))
driver = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(driver)

IDS = (3, 1, 5)


def reading(house, seq, channel=2, battery=1, humidity=55, temperature=22):
    return dict(model="WT450-TH", id=house, channel=channel, battery_ok=battery,
                humidity=humidity, temperature_C=temperature, seq=seq)


def bits(message, magic=12, fixed=3, flip=0):
    """Independent test oracle. Append parity counted separately in each column."""
    data = (f'{magic:04b}{message["id"]:04b}{message["channel"] - 1:02b}{fixed:02b}'
            f'{1 - message["battery_ok"]}{message["humidity"]:07b}'
            f'{int((message["temperature_C"] + 50) * 16):012b}{message["seq"]:02b}')
    assert len(data) == 34
    parity = ''.join(str(data[i::2].count("1") % 2) for i in (0, 1))
    return f'{int(data + parity, 2) ^ flip:036b}'


def runs(word, gap=3125):
    """Clock widths starting high. The last data level determines the trailer."""
    widths = []
    for bit in word:
        widths.extend([61, 61] if bit == "1" else [122])
    if len(widths) % 2 == 0:
        widths.append(183)
    return widths + [gap]


def signal(widths):
    return [1 - i % 2 for i, n in enumerate(widths) for _ in range(n)]


def capture(samples, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0), store=True)
    driver.arm(sim, wrong)
    setup = len(sim.out)
    source = iter(samples)
    result = driver.receive(sim, len(samples))
    assert setup == 485
    assert len(sim.out) == setup + len(samples) + driver.DRAIN
    assert not any(sim.oe) and not any(sim.out)
    assert sim.inp == [0] * setup + samples + [0] * driver.DRAIN
    return result


def series(house):
    return [reading(house, seq) for seq in (1, 2, 3)]


def expected_runs(messages, magic=12):
    return [n for m in messages for n in runs(bits(m, magic))]


def actual_runs(sim):
    assert len(sim.out) == len(sim.inp) == len(sim.oe) == len(sim.pc) == 23452
    assert not any(sim.inp)
    assert sim.oe == [0] * 314 + [1] * (len(sim.oe) - 314)
    assert sim.line(0) == sim.out
    levels = [(v, len(list(g))) for v, g in itertools.groupby(sim.line(0))]
    assert levels[0] == (0, 352)
    assert [v for v, _ in levels[1:]] == [1, 0] * (len(levels) // 2)
    assert 1 <= len(levels) // 2 <= 1200
    edge = 352
    for _, width in levels[1:]:
        dt = (round((edge + width) * 1e6 / driver.TX_HZ)
              - round(edge * 1e6 / driver.TX_HZ))
        assert 1 <= dt <= 100000 and dt == width * 16
        edge += width
    return [n for _, n in levels[1:]]


class WT450(unittest.TestCase):
    def test_registration(self):
        seeds = []
        for i in itertools.count():
            digest = hashlib.sha256(f"5:wt450:{i}".encode()).digest()
            house = int.from_bytes(digest, "big") % 15 + 1
            if house not in seeds:
                seeds.append(house)
            if len(seeds) == 3:
                break
        self.assertEqual(tuple(seeds), IDS)
        self.assertEqual(driver.TX_HZ, 62500)
        self.assertEqual(driver.RX_HZ, 62500)
        self.assertEqual(driver.DRAIN, 3644)
        programs = driver._programs()
        for fault in ("tx", "rx"):
            mutant = driver._programs(fault)
            diffs = [(k, pc, hex(a), hex(b)) for k, p in programs.items()
                     for pc, (a, b) in enumerate(zip(p.instructions,
                                                   mutant[k].instructions, strict=True)) if a != b]
            self.assertEqual(diffs, [("packet", 1, "0xe02c", "0xe02d")] if fault == "tx"
                             else [("decode", 17, "0xe04c", "0xe04d")])

    def test_send(self):
        for house in IDS:
            with self.subTest(house=house):
                messages = series(house)
                want = expected_runs(messages)
                good = actual_runs(driver.send(house))
                bad = actual_runs(driver.send(house, wrong=True))
                print("TX", house, "pairs", len(good)//2, len(bad)//2,
                      "packets", [f"{int(bits(m), 2):09X}" for m in messages])
                self.assertEqual(good, want)
                self.assertNotEqual(bad, want)
                self.assertEqual(bad, expected_runs(messages, magic=13))

    def test_receive(self):
        for house in IDS:
            with self.subTest(house=house):
                messages = series(house)
                samples = signal(expected_runs(messages))
                good = capture(samples)
                bad = capture(samples, wrong=True)
                print("RX", house, good, bad)
                self.assertEqual(good, messages)
                self.assertNotEqual(bad, messages)
                self.assertEqual(bad, [])

    def test_ranges_repeats_and_timing(self):
        low = reading(15, 0, 1, 0, 0, -35)
        high = reading(9, 3, 4, 1, 100, 75)
        mid = reading(6, 2, 3, 0, 82, -7.0625)
        messages = [low, high, mid, mid]
        samples = [0] * 7
        for m, delta in zip(messages, (-7, 7, -6, 6)):
            widths = runs(bits(m), gap=1125)
            samples += signal([n + delta if n in (61, 122) else n for n in widths])
        mid["temperature_C"] = -7.062
        self.assertEqual(capture(samples), messages)

    def test_reset_and_drain(self):
        a = reading(8, 1, 2, 1, 99, 74.9375)
        b = reading(2, 3, 1, 0, 1, 0)
        # Only an early second start is suppressed. Omit all final idle
        # clocks from the input so the fixed drain must complete the read.
        samples = (signal(runs(bits(a), gap=1124)) + signal(runs(bits(b)))
                   + signal(runs(bits(a), gap=0)))
        a["temperature_C"] = 74.938
        self.assertEqual(capture(samples), [a, a])

    def test_rejections_and_recovery(self):
        m = reading(12, 0, 4, 0, 36, 12.9375)
        invalid = [bits(m, magic=13), bits(m, fixed=2),
                   bits(m, flip=1), bits(m, flip=2), bits(m, flip=1 << 28),
                   bits(dict(m, humidity=101)), bits(dict(m, temperature_C=-35.0625)),
                   bits(dict(m, temperature_C=75.0625)), bits(m)[:-2], bits(m) + "11"]
        rows = [runs(word) for word in invalid]
        for n in (50, 80, 112, 135, 122):
            damaged = runs(bits(m))
            damaged[1] = n
            rows.append(damaged)
        rows.append(runs(bits(m)))
        m["temperature_C"] = 12.938
        self.assertEqual(capture([v for r in rows for v in signal(r)]), [m])
        self.assertEqual(capture([]), [])


if __name__ == "__main__":
    unittest.main()
