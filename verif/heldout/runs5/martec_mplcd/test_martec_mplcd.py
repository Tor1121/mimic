"""Pytest-discoverable checks. Only this bench supplies stimuli and inspects signals."""
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import sys
import unittest

from mimic.sim import Sim

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import driver
finally:
    sys.path.pop(0)


SEEDS = (2, 15, 14)
ROWS = ("1000101100100011000001", "1000000000100011001010", "1000100000100011001011")
SPEEDS = ("off", "high", "medium", "low")


def reading(identifier, level=25, speed=2):
    return {"model": "Martec-MPLCD", "id": identifier, "dimmer": level,
            "speed": SPEEDS[speed], "mic": "CHECKSUM"}


def checksum(bits):
    return sum(int(bits[k:k + 4], 2) for k in (1, 5, 9, 13)) % 16


def row_for(identifier, level, speed):
    address = "".join(str(1 - ((identifier >> i) & 1)) for i in range(4))
    code = 42 - level if level else 0
    data = f"1000{address}{code:07b}{speed:02b}0"
    return data + f"{checksum(data):04b}"


def stimulus(bits, gap, skew=0):
    """Synthetic row. Round cumulative edge times to the nearest RX tick."""
    samples = bytearray()
    elapsed = 0
    for i, bit in enumerate(bits):
        delta = skew if i % 2 else -skew
        high = (292 if bit == "1" else 648) + delta
        low = gap if i == len(bits) - 1 else 940 - high
        for value, duration in ((1, high), (0, low)):
            elapsed += duration
            stop = (elapsed * driver.RX_HZ + 500_000) // 1_000_000
            samples.extend(bytes([value]) * (stop - len(samples)))
    return samples


def inspect_tx(sim):
    """Recover a reading only if both complete rows and their checks agree."""
    assert driver.TX_HZ == 250_000
    assert len(sim.out) == len(sim.oe) == len(sim.inp) == len(sim.pc) == 24028
    assert not any(sim.inp)
    assert sim.oe == [0] * 301 + [1] * (len(sim.out) - 301)
    assert sim.out == sim.line(0)
    runs = [(level, 4 * len(list(g))) for level, g in groupby(sim.line(0))]
    assert runs[0][0] == 0 and runs[0][1] > 301 * 4
    assert len(runs) == 89
    frames = []
    for start, gap in ((1, 3000), (45, 50000)):
        bits = ""
        for i in range(22):
            (mark, high), (space, low) = runs[start + 2*i:start + 2*i + 2]
            assert (mark, space) == (1, 0)
            assert high in (292, 648)
            assert low == (gap if i == 21 else 940 - high)
            bits += "1" if high == 292 else "0"
        frames.append(bits)
    assert frames[0] == frames[1]
    bits = frames[0]
    assert bits[:4] == "1000" and bits[17] == "0"
    assert int(bits[1:17], 2) != 0
    identifier = int(bits[4:8][::-1], 2) ^ 15
    code = int(bits[8:15], 2)
    speed = int(bits[15:17], 2)
    assert 1 <= identifier <= 15 and code == 17 and speed == 2
    valid = int(bits[18:], 2) == checksum(bits)
    return bits, [reading(identifier, 42 - code, speed)] if valid else []


def exercise_rx(samples, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0), store=True)
    driver.arm(sim, wrong)
    before = len(sim.inp)
    source = iter(samples)
    result = driver.receive(sim, len(samples))
    assert before == 373
    assert len(sim.inp) == before + len(samples) + 4096
    assert bytes(sim.inp) == bytes(before) + samples + bytes(4096)
    assert not any(sim.oe) and not any(sim.out)
    return result


class TestMartec(unittest.TestCase):
    def test_seed_declaration(self):
        seeds = []
        i = 0
        while len(seeds) < 3:
            digest = sha256(f"5:martec_mplcd:{i}".encode()).digest()
            value = 1 + int.from_bytes(digest, "big") % 15
            if value not in seeds:
                seeds.append(value)
            i += 1
        self.assertEqual(tuple(seeds), SEEDS)
        self.assertEqual(tuple(row_for(i, 25, 2) for i in SEEDS), ROWS)

    def test_transmit(self):
        for wrong in (False, True):
            for value, row in zip(SEEDS, ROWS):
                with self.subTest(value=value, wrong=wrong):
                    sim = driver.send(value, wrong)
                    bits, observed = inspect_tx(sim)
                    print("TX", value, wrong, sim.out.index(1), bits, observed)
                    self.assertEqual(observed == [reading(value)], not wrong)
                    self.assertEqual(bits[:18], row[:18])
                    self.assertEqual(int(bits[18:], 2), (checksum(row) - wrong) % 16)

    def test_receive(self):
        for wrong in (False, True):
            for value, row in zip(SEEDS, ROWS):
                with self.subTest(value=value, wrong=wrong):
                    samples = stimulus(row, 3000) + stimulus(row, 50000)
                    observed = exercise_rx(samples, wrong)
                    print("RX", value, wrong, len(samples), observed)
                    self.assertEqual(observed == [reading(value)], not wrong)
                    self.assertEqual(observed, [reading(value ^ (15 if wrong else 0))])

    def test_order_and_repetition(self):
        fields = [(1, 0, 0), (1, 0, 0), (8, 1, 1), (10, 41, 3), (3, 7, 2)]
        samples = bytearray(421)
        for entry in fields:
            row = row_for(*entry)
            samples += stimulus(row, 3000, 75)
            samples += stimulus(row, 13000, -75)
        # Stop at the very last falling edge. The fixed drain must finish RX.
        observed = exercise_rx(samples[:-2600])
        self.assertEqual(observed, [reading(*entry) for entry in fields])

    def test_thresholds(self):
        # A row boundary requires more than 850 us, a new burst more
        # than 12000 us. Exercise both sides to within a clock.
        a, b, c = ROWS
        samples = (stimulus(a, 850) + stimulus(b, 13000)
                   + stimulus(c, 855) + stimulus(a, 12000)
                   + stimulus(b, 12005) + stimulus(a, 0))
        self.assertEqual(exercise_rx(samples), [reading(14), reading(2)])

    def test_invalid_and_recovery(self):
        row = ROWS[0]
        invalid = [
            "0" + row[1:],                 # first bit outside sum
            row[:17] + "1" + row[18:],    # fixed zero outside sum
            "1" + "0" * 21,                # valid sum but empty coverage
            row[:-1] + "0",               # bad check
            row[:-1], row + "1",          # wrong lengths
            row[:4] + "0" + row[5:],      # changed first nibble
            row[:16] + "1" + row[17:],    # changed last nibble
        ]
        samples = bytearray()
        for bits in invalid:
            samples += stimulus(bits, 15000)
        samples += stimulus(invalid[3], 3000) + stimulus(ROWS[1], 3000)
        samples += stimulus(ROWS[1], 3000) + stimulus(ROWS[1], 50000)
        self.assertEqual(exercise_rx(samples), [reading(15)])


if __name__ == "__main__":
    unittest.main()
