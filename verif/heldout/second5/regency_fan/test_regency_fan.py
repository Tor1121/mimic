"""pytest collection, also runnable with only Python's unittest.

All wire construction and trace inspection here are bench operations.
The receiver driver sees only the Sim and cycle count.
"""
import hashlib
import itertools
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "sw"))
import driver

from mimic.sim import Sim


CHANNELS = [11, 7, 8]
WIRE = {
    11: "0 0010 0100 10100000 1101",
    7:  "0 0001 0100 10100000 1111",
    8:  "0 1110 0100 10100000 0111",
}


def reading(channel, **payload):
    (command, value), = payload.items()
    return dict(model="Regency-Remote", channel=channel, mic="CHECKSUM", command=command, value=value)


def expected_tx(channel):
    return [reading(channel, fan_speed="speed 5")]


def seed_channels():
    result = []
    for i in itertools.count():
        digest = hashlib.sha256(f"5:regency_fan:{i}".encode()).digest()
        channel = 1 + int.from_bytes(digest, "big") % 15
        if channel not in result:
            result.append(channel)
        if len(result) == 3:
            return result


def tx_observation(sim):
    """Compare at pad level. A bad checksum yields no published reading."""
    assert driver.TX_HZ == 250_000
    assert len(sim.out) == len(sim.oe) == len(sim.pc) == len(sim.inp) == 20754
    assert not any(sim.inp)
    assert sim.oe == [0] * 192 + [1] * (20754 - 192)
    assert sim.out == sim.line(0)
    runs = [(level, len(list(group))) for level, group in itertools.groupby(sim.line(0))]
    assert runs[0] == (0, 230)
    assert len(runs) == 43
    bits = ""
    for index, (high, low) in enumerate(zip(runs[1::2], runs[2::2])):
        assert high[0] == 1 and low[0] == 0
        mark, space = high[1] * 4, low[1] * 4
        assert mark in (580, 976)
        assert space == (50000 if index == 20 else 1556 - mark)
        bits += "1" if mark == 976 else "0"
    assert bits[0] == "0"
    channel_code, command, value, check = (
        int(bits[a:b][::-1], 2) for a, b in ((1, 5), (5, 9), (9, 17), (17, 21))
    )
    valid = check == (channel_code + command + value % 16 + value // 16) % 16
    fields = (15 - channel_code, command, value, check)
    messages = []
    if valid and command == 2 and 1 <= value <= 7:
        messages.append(reading(fields[0], fan_speed=f"speed {value}"))
    return bits, fields, messages


def row(channel, command, value):
    """Independent synthetic stimulus builder, in chronological order."""
    coded = channel ^ 15
    check = (coded + command + (value & 15) + (value >> 4)) & 15
    return "0" + "".join(format(n, f"0{width}b")[::-1]
                         for n, width in ((coded, 4), (command, 4), (value, 8), (check, 4)))


def stimulus(rows, gap=15000, jitter=0, lead=0, final=0):
    # Round cumulative edge times, never use the transmitter to drive RX.
    levels = bytearray()
    us = 0

    def hold(level, duration):
        nonlocal us
        us += duration
        end = (us * driver.RX_HZ + 500_000) // 1_000_000
        levels.extend(bytes([level]) * (end - len(levels)))

    hold(0, lead)
    for n, bits in enumerate(rows):
        for i, bit in enumerate(bits):
            delta = jitter * ((n + i) % 3 - 1)
            high = (976 if bit == "1" else 580) + delta
            hold(1, high)
            if i + 1 < len(bits):
                hold(0, 1556 - high)
        hold(0, gap if n + 1 < len(rows) else final)
    return levels


def listen(levels, wrong=False):
    pad = iter(())
    sim = Sim(pads=lambda: next(pad, 0), store=True)
    driver.arm(sim, wrong)
    assert len(sim.out) == 429
    pad = iter(levels)
    result = driver.receive(sim, len(levels))
    assert len(sim.out) == 429 + len(levels) + 2048
    assert not any(sim.oe) and not any(sim.out)
    return result


class TestRegencyFan(unittest.TestCase):
    def test_send(self):
        self.assertEqual(seed_channels(), CHANNELS)
        for channel in CHANNELS:
            for wrong in (False, True):
                with self.subTest(channel=channel, wrong=wrong):
                    sim = driver.send(channel, wrong)
                    bits, fields, messages = tx_observation(sim)
                    intended = WIRE[channel].replace(" ", "")
                    check = {11: 11, 7: 15, 8: 14}[channel]
                    self.assertEqual(fields, (channel, 2, 4 if wrong else 5, check))
                    observed_target = intended[:9] + "0" + intended[10:] if wrong else intended
                    self.assertEqual(bits, observed_target)
                    self.assertEqual(messages == expected_tx(channel), not wrong)
                    if wrong:
                        self.assertEqual(messages, [])

    def test_receive_controls(self):
        for channel in CHANNELS:
            levels = stimulus([WIRE[channel].replace(" ", "")], final=50000)
            for wrong in (False, True):
                with self.subTest(channel=channel, wrong=wrong):
                    result = listen(levels, wrong)
                    self.assertEqual(result == expected_tx(channel), not wrong)
                    if wrong:
                        self.assertEqual(result, expected_tx(channel ^ 15))

    def test_repeats(self):
        levels = stimulus([row(9, 2, 7)] * 11, gap=15200, jitter=105, lead=19000)
        self.assertEqual(listen(levels), [reading(9, fan_speed="speed 7")] * 11)

    def test_commands(self):
        cases = [
            (1, 1, 0xC0, dict(fan_speed="stop")),
            (2, 2, 1, dict(fan_speed="speed 1")),
            (15, 4, 0, dict(light_intensity="0 %")),
            (3, 4, 99, dict(light_intensity="99 %")),
            (5, 5, 0, dict(light_delay="off")),
            (6, 5, 1, dict(light_delay="on")),
            (7, 6, 0x07, dict(fan_direction="clockwise")),
            (8, 6, 0x83, dict(fan_direction="counter-clockwise")),
        ]
        levels = stimulus([row(c, op, v) for c, op, v, _ in cases], gap=9000, jitter=80)
        self.assertEqual(listen(levels), [reading(c, **p) for c, _, _, p in cases])

    def test_bad_rows_and_recovery(self):
        good = row(4, 4, 57)
        flipped = good[:-1] + str(1 - int(good[-1]))
        bad = ["1" + good[1:], good[:20], good + "0", flipped]
        for command, value in [(0, 0), (1, 0xC1), (2, 0), (2, 8), (3, 1), (4, 100),
                               (4, 255), (5, 2), (6, 3), (6, 0x87), (7, 7), (15, 1)]:
            bad.append(row(12, command, value))
        levels = stimulus([good, *bad, good], gap=14500)
        self.assertEqual(listen(levels), [reading(4, light_intensity="57 %")] * 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
