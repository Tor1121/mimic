"""Offline pin and payload checks. Collect with pytest or run with unittest."""
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "sw"))
sys.path.insert(0, str(HERE))

import driver
from mimic.sim import Sim


def message(identifier, ok=1, button=1, channel=3, tenths=234, steps=6):
    return {"model": "Springfield-Soil", "id": identifier, "battery_ok": ok,
            "button": button, "transmit": ("AUTO", "MANUAL")[button],
            "channel": channel, "temperature_C": tenths / 10,
            "moisture": steps * 10, "mic": "CHECKSUM"}


def seeds():
    values = []
    i = 0
    while len(values) < 3:
        digest = sha256(f"5:springfield:{i}".encode()).digest()
        value = int.from_bytes(digest, "big") % 63 + 1
        if value not in values:
            values.append(value)
        i += 1
    return values


def row(identifier, ok, button, channel, tenths, steps):
    # Independent stimulus, never used by the chip driver.
    flags = ((1 - ok) << 3) + (button << 2) + channel - 1
    digits = f"{identifier:02x}{flags:x}{tenths % 4096:03x}{steps:x}"
    check = 0
    for digit in digits:
        check ^= int(digit, 16)
    return f"{int(digits, 16):028b}{check:04b}0000"


def burst(rows, mark=500, short=2000, long=4000, sep=7000, end=50000):
    samples = []

    def pulse(space):
        for level, us in ((1, mark), (0, space)):
            clocks, rem = divmod(us * driver.RX_HZ, 1_000_000)
            assert rem == 0
            samples.extend([level] * clocks)

    for i, bits in enumerate(rows):
        if i:
            pulse(sep)
        for bit in bits:
            pulse(long if bit == "1" else short)
    pulse(end)
    return samples


class Springfield(unittest.TestCase):
    def read_tx(self, sim):
        n = len(sim.out)
        self.assertEqual(len(sim.pc), n)
        self.assertEqual(sim.inp, [0] * n)
        self.assertEqual(sim.oe, [0] * 232 + [1] * (n - 232))
        self.assertEqual(sim.line(0), sim.out)  # no stray pad writes
        runs = [(level, len(list(samples))) for level, samples in groupby(sim.out)]
        self.assertEqual(runs.pop(0), (0, 326))
        self.assertEqual(len(runs), 222)
        # Compare both integer clocks and rounded absolute edge times.
        t = 326
        gaps = []
        for i, (level, clocks) in enumerate(runs):
            self.assertEqual(level, 1 - i % 2)
            start = round(t * 1_000_000 / driver.TX_HZ)
            t += clocks
            us = round(t * 1_000_000 / driver.TX_HZ) - start
            self.assertEqual(clocks * 1_000_000, us * driver.TX_HZ)
            self.assertTrue(1 <= us <= 100_000)
            if level:
                self.assertEqual(us, 500)
            else:
                gaps.append(us)
        self.assertEqual(t, n)
        self.assertEqual(gaps[36::37], [7000, 7000, 50000])
        rows = []
        for start in (0, 37, 74):
            symbols = gaps[start:start + 36]
            self.assertTrue(all(us in (2000, 4000) for us in symbols))
            bits = "".join("01"[us == 4000] for us in symbols)
            self.assertEqual(bits[32:], "0000")
            self.assertNotIn(bits[:32], ("0" * 32, "1" * 32))
            check = 0
            for i in range(0, 28, 4):
                check ^= int(bits[i:i+4], 2)
            self.assertEqual(check, int(bits[28:32], 2))
            rows.append(bits)
        self.assertEqual(rows, [rows[0]] * 3)
        bits = rows[0]
        temp = int(bits[12:24], 2) - 4096 * int(bits[12])
        steps = int(bits[24:28], 2)
        self.assertTrue(-300 <= temp <= 700 and steps <= 10)
        result = message(int(bits[:8], 2), 1 - int(bits[8]), int(bits[9]),
                         int(bits[10:12], 2) + 1, temp, steps)
        print("TX", n, "clocks", f"{int(bits, 2):09X}", result)
        return [result]

    def read_rx(self, samples, wrong=False):
        source = iter(())
        sim = Sim(pads=lambda: next(source, 0), store=True)
        driver.arm(sim, wrong)
        setup = len(sim.out)
        source = iter(samples)
        result = driver.receive(sim, len(samples))
        n = setup + len(samples) + 3072
        self.assertEqual(sim.inp, [0] * setup + samples + [0] * 3072)
        self.assertEqual(sim.oe, [0] * n)
        self.assertEqual(sim.out, [0] * n)
        self.assertEqual(len(sim.pc), n)
        print("RX", setup, "+", len(samples), "+ 3072 =", n, "clocks", result)
        return result

    def test_send(self):
        self.assertEqual(seeds(), [42, 15, 50])
        for value in seeds():
            expected = [message(value)]
            for wrong in (False, True):
                with self.subTest(value=value, wrong=wrong):
                    actual = self.read_tx(driver.send(value, wrong))
                    self.assertEqual(actual == expected, not wrong)
                    if wrong:
                        self.assertEqual(actual, [message(value, button=0)])

    def test_receive(self):
        for args in ((42, 1, 1, 3, 234, 6), (15, 0, 0, 1, -300, 0),
                     (50, 1, 0, 4, 700, 10)):
            expected = [message(*args)]
            samples = burst([row(*args)] * 3)
            for wrong in (False, True):
                with self.subTest(args=args, wrong=wrong):
                    actual = self.read_rx(samples, wrong)
                    self.assertEqual(actual == expected, not wrong)
                    if wrong:
                        self.assertEqual(actual, [dict(expected[0], battery_ok=1-args[1])])

    def test_order_optional_bit_and_drain(self):
        a = (201, 0, 1, 2, -1, 10)
        b = (255, 1, 0, 4, 700, 1)
        bits = row(*a)[:-4] + "10101"
        first = burst([bits] * 3, mark=375, short=2450, long=3750,
                      sep=6050, end=10000)
        last = burst([row(*b)] * 3, end=0)
        self.assertEqual(self.read_rx(first + first + last),
                         [message(*a), message(*a), message(*b)])

    def test_thresholds_and_last_row(self):
        # Adjacent to 3, 5 and 9.2 ms. The last valid row needs the full
        # positive temperature comparison after the end of input.
        args = (8, 1, 1, 2, 700, 10)
        bits = row(*args)
        near = burst([bits] * 3, short=2975, long=3025, sep=5025, end=9225)
        late = burst([bits], long=4975, end=0)
        self.assertEqual(self.read_rx(near + late), [message(*args)] * 2)

    def test_invalid_and_resynchronization(self):
        args = (77, 1, 0, 3, -127, 2)
        good = row(*args)
        bad = good[:28] + str(1-int(good[28])) + good[29:]
        invalid = [bad, "0"*32+"1010", "1"*32+"0000", good[:-1], good+"10",
                   row(7, 1, 0, 1, 701, 2), row(7, 1, 0, 1, -301, 2),
                   row(7, 1, 0, 1, 0, 11)]
        for bits in invalid:
            with self.subTest(bits=bits):
                self.assertEqual(self.read_rx(burst([bits])), [])
        self.assertEqual(self.read_rx(burst([bad, good, good])), [message(*args)])
        self.assertEqual(self.read_rx([]), [])


if __name__ == "__main__":
    unittest.main()
