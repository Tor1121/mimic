"""Pytest-discoverable local checks, also runnable with plain unittest."""
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "sw")]
import driver as dut
from mimic.sim import Sim


TX_CASES = (
    (35, "0A04774274D", "0A04674274C"),
    (27, "0A03774274C", "0A03674274B"),
    (53, "0A06B742743", "0A06A742742"),
)


def tx_audit(sim):
    """Independent pin check. Return the actual rows and all valid readings."""
    assert dut.TX_HZ == 20000
    assert len(sim.inp) == len(sim.out) == len(sim.oe) == len(sim.pc)
    assert not any(sim.inp)
    assert sim.oe == [0] * 319 + [1] * (len(sim.oe) - 319)
    assert all(v in (0, 1) for v in sim.out)
    assert sim.line(0) == sim.out
    runs = [(v, len(list(g))) for v, g in groupby(sim.out)]
    assert runs[0] == (0, 367)
    assert len(runs) == 1 + 2 * 88
    bits = ""
    for i, ((mark, high), (space, low)) in enumerate(zip(runs[1::2], runs[2::2])):
        assert (mark, space) == (1, 0)
        assert high * 50 in (550, 1400)
        assert low * 50 == (30000 if i in (43, 87) else 1000)
        bits += "1" if high * 50 == 550 else "0"

    rows, answers = [], []
    for offset in (0, 44):
        row = bits[offset:offset + 44]
        digits = [int(row[k:k+4], 2) for k in range(0, 44, 4)]
        rows.append(f"{int(row, 2):011X}")
        assert digits[:3] == [0, 10, 0]
        assert digits[5:8] == [7, 4, 2]
        assert digits[8:10] == digits[5:7]
        assert digits[10] == sum(digits[:10]) % 16
        ident = int(row[12:19], 2)
        if row[19:32].count("1") % 2 == 0:
            temp = (int(rows[-1][5:8]) - 500) / 10
            answers.append(dict(model="LaCrosse-TX", id=ident,
                                temperature_C=temp, mic="PARITY"))
    return rows, answers


def bits(hex_row):
    return f"{int(hex_row, 16):044b}"


def signal(row_bits, gap=2400, jitter=False):
    """Independent test source in 12.5 us clocks. gap replaces the last low."""
    data = bytearray()
    for i, bit in enumerate(row_bits):
        delta = (i * 13 % 25 - 12) if jitter else 0
        data.extend([1] * ((44 if bit == '1' else 112) + delta))
        data.extend([0] * (gap if i == len(row_bits)-1 else 80 - delta))
    return data


def run_rx(data, wrong=False):
    # The callback is passive throughout setup and returns zero after the input.
    samples = iter(())
    sim = Sim(pads=lambda: next(samples, 0), store=True)
    dut.arm(sim, wrong=wrong)
    start = len(sim.oe)
    samples = iter(data)
    result = dut.receive(sim, len(data))
    assert start == 614
    assert len(sim.oe) == start + len(data) + dut.RX_DRAIN
    assert sim.inp == [0] * start + list(data) + [0] * dut.RX_DRAIN
    assert not any(sim.oe)
    return result


RX_CASES = (
    ("0A092377370", dict(model="LaCrosse-TX", id=73, temperature_C=-12.3, mic="PARITY")),
    ("0AEFF615619", dict(model="LaCrosse-TX", id=127, humidity=61.5, mic="PARITY")),
    ("0AA03ABCABD", dict(model="LaCrosse-TX5U", id=1, rain_count=2748,
                        rain_in=28.854, mic="PARITY")),
)


class TestLaCrosse(unittest.TestCase):
    def test_transmit_and_control(self):
        seeds = []
        i = 0
        while len(seeds) < 3:
            digest = sha256(f"5:lacrossetx:{i}".encode()).digest()
            value = 1 + int.from_bytes(digest, "big") % 63
            if value not in seeds:
                seeds.append(value)
            i += 1
        self.assertEqual(seeds, [case[0] for case in TX_CASES])
        for ident, row, faulty in TX_CASES:
            expected = [dict(model="LaCrosse-TX", id=ident,
                             temperature_C=24.2, mic="PARITY")] * 2
            for wrong in (False, True):
                with self.subTest(ident=ident, wrong=wrong):
                    sim = dut.send(ident, wrong)
                    rows, actual = tx_audit(sim)
                    print("TX", ident, wrong, len(sim.out), rows, actual)
                    self.assertEqual(actual == expected, not wrong)
                    self.assertEqual(rows, [faulty if wrong else row] * 2)
                    if wrong:
                        self.assertEqual(actual, [])

    def test_receive_and_control(self):
        for i, (row, reading) in enumerate(RX_CASES):
            data = bytearray(i * 347) + signal(bits(row)) + signal(bits(row))
            for wrong in (False, True):
                with self.subTest(row=row, wrong=wrong):
                    answers = run_rx(data, wrong)
                    print("RX", row, wrong, len(data), answers)
                    self.assertEqual(answers == [reading, reading], not wrong)
                    if wrong:
                        self.assertEqual(answers, [])

    def test_mixed_and_end_of_recording(self):
        # Across the 3000 us row limit and below the 8000 us reset.
        data = bytearray(673)
        for row, _ in RX_CASES:
            data += signal(bits(row), gap=320, jitter=True)
        data += signal(bits("0AA04FFFFF3"), gap=320)
        data += signal(bits("0A00000000A"), gap=320)
        data += signal(bits("0A00499999B"), gap=0)
        expected = [r for _, r in RX_CASES] + [
            dict(model="LaCrosse-TX5U", id=2, rain_count=4095,
                 rain_in=42.9975, mic="PARITY"),
            dict(model="LaCrosse-TX", id=0, temperature_C=-50.0, mic="PARITY"),
            dict(model="LaCrosse-TX", id=2, temperature_C=49.9, mic="PARITY"),
        ]
        self.assertEqual(run_rx(data), expected)

    def test_rejection_and_recovery(self):
        valid = bits(RX_CASES[0][0])
        damaged = [
            valid[:-1], valid + "0",
            bits("0B092377371"),  # wrong header, updated sum
            bits("0A092377371"),  # checksum only
            bits("0A093377371"),  # parity only, updated sum
            bits("0A092377471"),  # wrong repeated byte, updated sum
            bits("0A51212312B"),  # unknown type
            bits("0A0051A01A5"),  # nondecimal temperature
            bits("0AEC00FF0F1"),  # humidity omission
        ]
        data = bytearray()
        for row in damaged:
            data += signal(row, gap=720)
        data += signal(valid, gap=0)
        self.assertEqual(run_rx(data), [RX_CASES[0][1]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
