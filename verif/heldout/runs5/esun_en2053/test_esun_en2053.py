"""Pytest collection and a dependency-free entry point for this export."""
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import sys
from time import perf_counter
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "sw")]
from mimic.sim import Sim
from driver import TX_HZ, RX_HZ, DRAIN, arm, receive, send


def seeds():
    values = []
    i = 0
    while len(values) < 3:
        digest = sha256(f"5:esun_en2053:{i}".encode()).digest()
        v = 50 + int.from_bytes(digest, "big") % 101
        if v not in values:
            values.append(v)
        i += 1
    assert values == [56, 119, 87]
    return values


def row(a, b, prefix=0xC0):
    """Independent reference used only for locally authored messages."""
    data = bytes((prefix, a >> 4, (a & 15) * 16 + (b >> 8), b & 255))
    check = sum(data) % 8
    for i, byte in enumerate(data):
        if byte.bit_count() % 2 == 0:
            check |= 16 << i
    return "".join(f"{n:08b}" for n in (*data, check))


def reading(a, b):
    d = dict(model="Esun-EN2053", mic="CHECKSUM")
    if a != 0xFD6:
        d["temperature_1_F"] = a
    if b != 0xFD6:
        d["temperature_2_F"] = b
    return d


def inspect_send(sim):
    """Read only the finished bench. Verify every pad clock and gap."""
    assert TX_HZ == 250_000
    n = len(sim.out)
    assert len(sim.inp) == len(sim.oe) == len(sim.pc) == n
    assert not any(sim.inp)
    assert set(sim.out) == {0, 1}
    first = sim.out.index(1)
    drive = sim.oe.index(1)
    assert 0 < drive < first
    assert sim.oe == [0] * drive + [1] * (n - drive)
    assert sim.line(0) == sim.out
    runs = [(k, sum(1 for _ in g)) for k, g in groupby(sim.line(0))]
    assert runs[0] == (0, first)
    assert len(runs) == 1 + 2 * 369
    pairs = iter(zip(runs[1::2], runs[2::2]))
    rows = []
    for i in range(9):
        bits = ""
        for _ in range(40):
            hi, lo = next(pairs)
            assert hi == (1, 109) and lo in ((0, 256), (0, 500))
            bits += "1" if lo[1] == 500 else "0"
        rows.append(bits)
        assert next(pairs) == ((1, 109), (0, 988 if i < 8 else 12500))
    assert len(set(rows)) == 1
    bits = rows[0]
    a = int(bits[8:20], 2)
    b = int(bits[20:32], 2)
    print(f"clocks={n} OE={drive} first={first} row={int(bits,2):010X} x9")
    return [reading(a, b)] if bits == row(a, b) else []


def burst(rows, *, jitter=False, tail=50_000):
    """Sample ideal edge times once, optionally with deterministic jitter."""
    assert RX_HZ == 100_000
    recording = bytearray()
    us = 0

    def level(bit, width):
        nonlocal us
        us += width
        recording.extend(bytes([bit]) * ((us + 5) // 10 - len(recording)))

    for j, data in enumerate(rows):
        for i, c in enumerate(data):
            delta = ((i * 83 + j * 31) % 241 - 120) if jitter else 0
            level(1, 436 - delta)
            level(0, (1024 if c == '0' else 2000) + delta)
        level(1, 436)
        level(0, 3952 if j + 1 < len(rows) else tail)
    return recording


def listen(recording, wrong=False):
    samples = iter(())
    sim = Sim(store=True, pads=lambda: next(samples, 0))
    arm(sim, wrong)
    setup = len(sim.out)
    samples = iter(recording)
    got = receive(sim, len(recording))
    assert len(sim.out) == setup + len(recording) + DRAIN
    assert not any(sim.oe) and not any(sim.out)
    assert bytes(sim.inp[setup:]) == recording + bytes(DRAIN)
    print(f"setup={setup} input={len(recording)} clocks={len(sim.out)} result={got}")
    return got


class EsunTests(unittest.TestCase):
    def test_send(self):
        for v in seeds():
            for wrong in (False, True):
                with self.subTest(v=v, wrong=wrong):
                    print(f"TX {v=} {wrong=}", end=" ")
                    result = inspect_send(send(v, wrong))
                    self.assertEqual(result, [] if wrong else [reading(v, 72)])

    def test_receive(self):
        for v in seeds():
            data = burst([row(v, 72)] * 9)
            for wrong in (False, True):
                with self.subTest(v=v, wrong=wrong):
                    print(f"RX {v=} {wrong=}", end=" ")
                    result = listen(data, wrong)
                    self.assertEqual(result, [] if wrong else [reading(v, 72)])

    def test_bursts(self):
        absent = 0xFD6
        a, b, c = row(0, absent), row(absent, 389), row(92, 61)
        # Non-adjacent matches, repeats across bursts, both omissions,
        # sliced last space and a recording starting on the first mark.
        data = (burst([c, a, b, a, c], jitter=True) + burst([b, b]) +
                burst([b, b]) + burst([row(absent, absent)] * 2) +
                burst([c, c], tail=0))
        self.assertEqual(listen(data), [
            reading(0, absent), reading(absent, 389), reading(absent, 389),
            reading(absent, absent), reading(92, 61)])

    def test_reject(self):
        a, b = row(75, 69), row(75, 70)
        # Wrong prefix with recomputed check, every single check-bit
        # fault, wrong lengths, distinct rows and split singletons.
        errors = [row(75, 69, 0xC1), row(75, 69, 0x80), a[:-1], a + "0"]
        errors.extend(f"{int(a, 2) ^ (1 << i):040b}" for i in range(8))
        data = b"".join(burst([bad, bad]) for bad in errors)
        data += burst([a, b]) + burst([b]) + burst([b])
        self.assertEqual(listen(data), [])


if __name__ == "__main__":
    start = perf_counter()
    try:
        unittest.main(verbosity=2)
    finally:
        print(f"Elapsed {perf_counter() - start:.3f} s")
