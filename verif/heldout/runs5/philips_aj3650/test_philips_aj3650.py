"""Offline tests, discoverable by both pytest and unittest. Only synthetic RX input."""
import hashlib
import itertools
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "sw")]

import driver
from mimic.sim import Sim


SEEDS = (20, 19, 14)
BODIES = (0x12AF0015, 0x12AC8012, 0x12A00012)
CONTROLS = (0x10AF001F, 0x10AC8018, 0x10A00018)


def reading(value, channel=1, healthy=1):
    return dict(model="Philips-Temperature", channel=channel,
                temperature_C=float(value), battery_ok=healthy)


def crc(bits):
    state = 1
    for bit in bits:
        feedback = (state >> 3) ^ int(bit)
        state = ((state << 1) & 15) ^ (9 if feedback else 0)
    return state


def body(raw, code=2, low=0, kind=1, reserved=0, tail=1):
    data = f"{kind:04b}{code:04b}{raw:010b}{reserved:07b}{low:01b}{tail:02b}"
    return (int(data, 2) << 4) | crc(data)


def packet(word, masks=(0, 0, 0)):
    return "0000" + "".join(f"0000{word ^ m:032b}" for m in masks)


def inspect_send(sim):
    # Include setup and final hold, and derive every duration from edge indices.
    assert driver.TX_HZ == 4000
    n = len(sim.out)
    assert n == len(sim.inp) == len(sim.oe) == len(sim.pc)
    assert not any(sim.inp) and all(v in (0, 1) for v in sim.out)
    first_drive = sim.oe.index(1)
    assert sim.oe == [0] * first_drive + [1] * (n - first_drive)
    levels = sim.line(0)
    assert levels == sim.out and levels[0] == levels[-1] == 0
    edges = [i for i in range(1, n) if levels[i] != levels[i-1]] + [n]
    assert first_drive < edges[0] and len(edges) == 225
    times = [round(i * 1_000_000 / driver.TX_HZ) for i in edges]
    bits = ""
    for k in range(112):
        start, fall, end = times[2*k:2*k+3]
        high, space = fall - start, end - fall
        assert high in (2000, 6000)
        assert space == {39: 29000, 75: 29000, 111: 50000}.get(k, 8000 - high)
        bits += "1" if high == 6000 else "0"
    assert bits[:4] == "0000"
    copies = [bits[i:i+36] for i in (4, 40, 76)]
    assert len(set(copies)) == 1 and copies[0][:4] == "0000"
    b = copies[0][4:]
    assert len(b) == 32 and b[:4] == "0001"
    assert b[18:25] == "0000000" and b[26:28] == "01"
    assert int(b[28:], 2) == crc(b[:28]) and crc(b) == 0
    code = int(b[4:8], 2)
    actual = [reading((int(b[8:18], 2) - 500) / 10,
                      {0: 2, 2: 1, 4: 3}.get(code, 0), 1 - int(b[25]))]
    return actual, int(b, 2), (first_drive, edges[0], n)


def signal(bits, separator=232, final=400, jitter=False):
    """Independent 8 kHz stimulus with lengths in chip clocks."""
    samples = bytearray()
    for i, bit in enumerate(bits):
        mark = (48 if bit == "1" else 16) + (i % 9 - 4 if jitter else 0)
        gap = separator if i in (39, 75) else 64 - mark
        samples.extend(bytes([1]) * mark)
        samples.extend(bytes(final if i == len(bits) - 1 else gap))
    return samples


def run_rx(samples, wrong=False):
    it = iter(())
    sim = Sim(pads=lambda: next(it, 0), store=True)
    driver.arm(sim, wrong)
    start = len(sim.out)
    it = iter(samples)
    result = driver.receive(sim, len(samples))
    assert driver.RX_HZ == 8000 and start == 597
    assert len(sim.out) == start + len(samples) + driver.DRAIN
    assert not any(sim.oe) and not any(sim.out)
    return result


class TestPhilips(unittest.TestCase):
    def test_seed_order(self):
        values = []
        for i in itertools.count():
            digest = hashlib.sha256(f"5:philips_aj3650:{i}".encode()).digest()
            value = 5 + int.from_bytes(digest, "big") % 31
            if value not in values:
                values.append(value)
            if len(values) == 3:
                break
        self.assertEqual(tuple(values), SEEDS)

    def test_send_and_control(self):
        for value, good_word, bad_word in zip(SEEDS, BODIES, CONTROLS):
            expected = [reading(value)]
            for wrong in (False, True):
                actual, word, clocks = inspect_send(driver.send(value, wrong))
                print("TX", value, wrong, f"{word:08X}", clocks, actual)
                self.assertEqual(actual == expected, not wrong)
                self.assertEqual(word, bad_word if wrong else good_word)
                self.assertEqual(clocks, (228, 312, 4304 if value == 20 else 4256))
                self.assertEqual(actual, [reading(value, 2 if wrong else 1)])

    def test_receive_and_control(self):
        for value, word in zip(SEEDS, BODIES):
            self.assertEqual(body(value * 10 + 500), word)
            samples = signal(packet(word))
            expected = [reading(value)]
            for wrong in (False, True):
                actual = run_rx(samples, wrong)
                print("RX", value, wrong, len(samples), actual)
                self.assertEqual(actual == expected, not wrong)
                self.assertEqual(actual, [reading(value, healthy=int(not wrong))])

    def test_vote_and_repeated_bursts(self):
        # No copy has a good CRC. Errors affect different columns, including CRC.
        word = body(452, code=4, low=1)
        bits = packet(word, (1 << 30, 1 << 15, 1))
        self.assertTrue(all(crc(bits[i:i+32]) for i in (8, 44, 80)))
        burst = signal(bits, separator=239, final=240, jitter=True)
        samples = (bytes(313) + burst + burst + signal(packet(body(0, 0)))
                   + signal(packet(body(1023, 15, 1)), final=0))
        self.assertEqual(run_rx(samples), [reading(-4.8, 3, 0)] * 2
                         + [reading(-50, 2), reading(52.3, 0, 0)])

    def test_rejection_and_recovery(self):
        bits = packet(BODIES[0])
        malformed = [
            "1" + bits[1:], bits[:39], bits[:74], bits[:-1], bits + "0",
            packet(BODIES[0], (1, 1, 0)), packet(body(700, kind=3)),
            packet(body(700, reserved=2)), packet(body(700, tail=3)),
        ]
        samples = b"".join(signal(b) for b in malformed)
        samples += signal(bits, separator=240) + signal(packet(BODIES[1]), final=0)
        self.assertEqual(run_rx(samples), [reading(19)])

    def test_width_boundary(self):
        # One clock either side of 4 ms. End the recording at the final fall.
        samples = bytearray()
        for i, bit in enumerate(packet(BODIES[2])):
            mark = 33 if bit == "1" else 31
            samples.extend(bytes([1]) * mark)
            if i < 111:
                samples.extend(bytes(64 - mark))
        self.assertEqual(run_rx(samples), [reading(14)])

    def test_idle(self):
        self.assertEqual(run_rx(bytes(4031)), [])


if __name__ == "__main__":
    unittest.main()
