"""Pytest-discoverable tests. Also executable with the standard library."""
import hashlib
from itertools import groupby
import unittest

from mimic.sim import Sim

import driver


SEEDS = ((19, "ff562f3bffbf"), (26, "ff562f42ffc6"), (30, "ff562f46ffca"))


def reading(t, channel=2, moisture=47):
    return dict(model="Opus-XT300", channel=channel, moisture=moisture,
                temperature_C=t, mic="CHECKSUM")


def bits(row):
    return "".join(f"{b:08b}" for b in bytes.fromhex(row))


def pulses(data, gap=12500, skew=0):
    """Independent local stimulus. Durations in 4 us clocks."""
    wave = bytearray()
    for i, digit in enumerate(data):
        high = (136 if digit == "1" else 233) + skew
        low = gap if i == len(data) - 1 else 125 - skew
        wave += b"\x01" * high + b"\x00" * low
    return wave


def compare(row, expected):
    """Reference checks for our stated send profile, including both FFs."""
    a, b, m, t, f, s = row
    total = sum(row[1:5]) % 256
    if (a, f) != (255, 255) or not 84 <= b <= 87 or m > 101 or t > 140:
        return False
    if total and total != s:
        return False
    return [reading(t - 40, b - 84, m)] == expected


class TestOpus(unittest.TestCase):
    def test_seeds(self):
        values = []
        for i in range(3):
            digest = hashlib.sha256(f"5:opus_xt300:{i}".encode()).digest()
            values.append(5 + int.from_bytes(digest, "big") % 31)
        self.assertEqual(values, [19, 26, 30])

    def inspect_tx(self, sim):
        self.assertEqual(driver.TX_HZ, 250000)
        n = len(sim.out)
        self.assertEqual(sim.inp, [0] * n)
        self.assertEqual(sim.oe, [0] * 205 + [1] * (n - 205))
        self.assertEqual(sim.out, sim.line(0))
        self.assertEqual(len(sim.pc), n)
        runs = [(level, len(list(samples))) for level, samples in groupby(sim.line(0))]
        self.assertEqual(runs[0], (0, 219))
        self.assertEqual([v for v, _ in runs], [0] + [1, 0] * 48)
        marks = [width * 4 for _, width in runs[1::2]]
        spaces = [width * 4 for _, width in runs[2::2]]
        self.assertEqual(spaces, [500] * 47 + [50000])
        self.assertEqual(set(marks), {544, 932})
        digits = "".join("1" if width == 544 else "0" for width in marks)
        return int(digits, 2).to_bytes(6, "big")

    def test_send(self):
        for t, row in SEEDS:
            for wrong in (False, True):
                with self.subTest(t=t, wrong=wrong):
                    sim = driver.send(t, wrong=wrong)
                    actual = self.inspect_tx(sim)
                    wanted = bytes.fromhex(row)
                    verdict = compare(actual, [reading(t)])
                    print("TX", t, wrong, len(sim.out), actual.hex(), verdict)
                    self.assertEqual(verdict, not wrong)
                    self.assertEqual(actual[:5], wanted[:5])
                    self.assertEqual(actual[5], wanted[5] - int(wrong))

    def listen(self, wave, wrong=False):
        self.assertEqual(driver.RX_HZ, 250000)
        stream = iter(())
        sim = Sim(pads=lambda: next(stream, 0))
        driver.arm(sim, wrong=wrong)
        setup = len(sim.oe)
        self.assertEqual(setup, 439)
        stream = iter(wave)
        observed = driver.receive(sim, len(wave))
        self.assertEqual(len(sim.oe), setup + len(wave) + 10000)
        self.assertFalse(any(sim.oe))
        self.assertFalse(any(sim.out))
        print("RX", wrong, len(wave), len(sim.oe), observed)
        return observed

    def test_receive(self):
        for t, row in SEEDS:
            wave = pulses(bits(row))
            for wrong in (False, True):
                with self.subTest(t=t, wrong=wrong):
                    got = self.listen(wave, wrong)
                    self.assertEqual(got == [reading(t)], not wrong)
                    self.assertEqual(got, [reading(t, channel=1 if wrong else 2)])

    def test_multiple_and_invalid(self):
        # Nominal ranges plus inward mark deviations of 120 us.
        wave = bytearray(17)
        for row in (
            "ff570000ff56",    # zero payload, lower temperature bound
            "ff570000ff56",    # duplicate
            "ff562f3bffbe",    # checksum off by one
            "ff55668cff46",    # moisture 102, sum correct
            "ff55658dff46",    # temperature code 141, sum correct
            "fe55658cff45",    # bad start for b1 = 55
            "00000000ffff",    # zero first 32, sum correct
            "ff546548ffab",    # 84+101+72+255 = 512, comparison bypass
            "ff55658cff45",    # both upper bounds
        ):
            wave += pulses(bits(row), gap=2750, skew=30 if row[2:4] == "57" else -30)
        wave += pulses(bits(SEEDS[0][1])[:-1], gap=8000)
        wave += pulses(bits(SEEDS[0][1]) + "1", gap=3000)
        wave += pulses(bits(SEEDS[2][1]), gap=0)
        self.assertEqual(self.listen(wave), [
            reading(-40, 3, 0), reading(-40, 3, 0), reading(32, 0, 101),
            reading(100, 1, 101), reading(30)])

    def test_gap_boundary(self):
        # 10004 us separates rows after either kind of mark.
        # Exactly 10000 us leaves a single overlong row.
        a, b, c = (bits(row) for _, row in SEEDS)
        # A truncated row ending on the OSR save must resync too.
        wave = (pulses(a[:32], 2501) + pulses(a, 2501) + pulses(b, 2501) +
                pulses(c, 2500) + pulses(a, 0))
        self.assertEqual(self.listen(wave), [reading(19), reading(26)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
