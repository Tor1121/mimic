"""Local vectors only. Collected by pytest, also runnable with unittest."""
import hashlib
import itertools
import unittest
from pathlib import Path
from time import perf_counter

from mimic import regs as R
from mimic.asm import assemble
from mimic.sim import Sim

import driver


def reading(device, battery, channel, tenths):
    return {"model": "Rubicson-Temperature", "id": device, "channel": channel,
            "battery_ok": battery, "temperature_C": tenths / 10, "mic": "CRC"}


def crc(bits):
    # Byte-at-a-time reference over four bytes, last low nibble zero.
    register = 0x6C
    for byte in (int(bits + "0000", 2)).to_bytes(4, "big"):
        register ^= byte
        for _ in range(8):
            register = ((register << 1) ^ (0x31 if register & 128 else 0)) & 255
    return register


def row(device, battery, channel, tenths, *, reserved=0, constant=15):
    bits = (f"{device:08b}{battery:b}{reserved:b}{channel - 1:02b}"
            f"{tenths & 4095:012b}{constant:04b}")
    return bits + f"{crc(bits):08b}"


def decode(bits):
    if (len(bits) != 36 or bits[9] != "0" or bits[24:28] != "1111"
            or int(bits[28:], 2) != crc(bits[:28])):
        return []
    temperature = int(bits[12:24], 2) - 4096 * int(bits[12])
    return [reading(int(bits[:8], 2), int(bits[8]),
                    int(bits[10:12], 2) + 1, temperature)]


def observe_tx(sim):
    # Check every clock, including setup, before interpreting the signal.
    assert len(sim.out) == len(sim.oe) == len(sim.inp) == len(sim.pc)
    assert not any(sim.inp)
    assert set(sim.out) == {0, 1}
    first = sim.out.index(1)
    enabled = sim.oe.index(1)
    assert 0 < enabled < first
    assert sim.oe == [0] * enabled + [1] * (len(sim.oe) - enabled)
    assert sim.line(0) == sim.out
    runs = [(level, len(list(group))) for level, group in itertools.groupby(sim.out)]
    assert runs[0] == (0, first)
    assert len(runs) == 889
    widths = []
    edge = first
    for level, clocks in runs[1:]:
        finish = edge + clocks
        us = (round(finish * 1_000_000 / driver.TX_HZ)
              - round(edge * 1_000_000 / driver.TX_HZ))
        assert 1 <= us <= 100_000
        assert us * driver.TX_HZ == clocks * 1_000_000
        if level:
            assert us == 500
        else:
            widths.append(us)
        edge = finish
    assert edge == len(sim.out)
    copies = []
    for i in range(12):
        bits = "".join({1000: "0", 2000: "1"}[w] for w in widths[37*i:37*i+36])
        copies.append(bits)
        assert widths[37*i+36] == (4000 if i < 11 else 50000)
    assert len(set(copies)) == 1
    return copies[0], decode(copies[0])


def burst(rows, *, jitter=False, tail=2000):
    # Independent pad source. Lengths in 25 us clocks, no TX driver.
    data = bytearray()
    for j, bits in enumerate(rows):
        for i, bit in enumerate(bits):
            d = ((7*i + j) % 13 - 6) if jitter else 0
            data.extend(b"\1" * (20 - d))
            data.extend(b"\0" * ((40 if bit == "0" else 80) + d))
        data.extend(b"\1" * 20)
        if j == len(rows) - 1:
            data.extend(b"\0" * tail)
        else:
            data.extend(b"\0" * (160 + (10 * (-1)**j if jitter else 0)))
    return data


def run_rx(data, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0), store=True)
    driver.arm(sim, wrong)
    start = len(sim.oe)
    source = iter(data)
    answer = driver.receive(sim, len(data))
    assert len(sim.oe) == start + len(data) + driver.DRAIN
    assert not any(sim.oe) and not any(sim.out)
    assert sim.inp == [0] * start + list(data) + [0] * driver.DRAIN
    print("RX", wrong, start, len(data), len(sim.oe), answer)
    return answer


class TestRubicson(unittest.TestCase):
    def test_programs(self):
        programs = assemble(Path(driver.__file__).with_name("rubicson.pio").read_text())
        counts = {k: len(v.instructions) for k, v in programs.items()}
        print(counts)
        assert all(0 < n <= 32 for n in counts.values())
        for wrong in (False, True):
            sim = Sim()
            driver.arm(sim, wrong)
            assert sim.bus.read(R.STORE_BANK) == 5
            assert sim.bus.read(R.PIO_COMPAT) == sim.bus.read(R.INPUT_SYNC_BYPASS) == 0
            for sm in range(4):
                assert sim.bus.read(R.sm_reg(sm, R.SM_CLKDIV)) == 1 << 16

    def test_transmit(self):
        seeds = []
        for i in itertools.count():
            digest = hashlib.sha256(f"5:rubicson:{i}".encode()).digest()
            device = int.from_bytes(digest, "big") % 63 + 1
            if device not in seeds:
                seeds.append(device)
            if len(seeds) == 3:
                break
        assert seeds == [1, 41, 48]
        for device in seeds:
            expected = [reading(device, 1, 3, 215)]
            image = row(device, 1, 3, 215)
            for wrong in (False, True):
                with self.subTest(device=device, wrong=wrong):
                    sim = driver.send(device, wrong)
                    bits, got = observe_tx(sim)
                    print("TX", wrong, device, len(sim.out), sim.oe.index(1),
                          sim.out.index(1), f"{int(bits, 2):09X}", got)
                    assert bits[:28] == image[:28]
                    assert (got == expected) == (not wrong)
                    assert (bits == image) == (not wrong)
                    assert sim.bus.read(R.STORE_BANK) == 0
                    assert sim.bus.read(R.PIO_COMPAT) == sim.bus.read(R.INPUT_SYNC_BYPASS) == 0
                    for sm in range(2):
                        assert sim.bus.read(R.sm_reg(sm, R.SM_CLKDIV)) == 1 << 16

    def test_receive(self):
        for fields in [(1, 1, 3, 215), (252, 0, 1, -123), (0, 1, 4, -2048)]:
            expected = [reading(*fields)]
            data = burst([row(*fields)] * 12)
            for wrong in (False, True):
                with self.subTest(fields=fields, wrong=wrong):
                    got = run_rx(data, wrong)
                    assert len(got) == 1
                    assert (got == expected) == (not wrong)
                    if wrong:
                        assert got[0]["id"] == 255 - fields[0]

    def test_boundaries(self):
        a, b = (73, 0, 2, 0), (255, 1, 4, 2047)
        p, q = row(*a), row(*b)
        damaged = p[:-1] + str(1 - int(p[-1]))
        # Ignore up to two trailing bits. Include dissimilar valid rows,
        # an invalid row, early breaks, repeated bursts and a short tail.
        data = (b"\0" * 57 + burst([q, p, damaged, p + "1", q, p + "01"], jitter=True)
                + burst([p, p, p]) + burst([q[:16], q[:30], q, q, q], tail=0))
        assert run_rx(data) == [reading(*a), reading(*a), reading(*b)]

    def test_late_match(self):
        fields = (37, 0, 4, -1)
        rows = [row(i, 1, 1, 0) for i in range(9)] + [row(*fields)] * 3
        # A second burst follows just beyond reset. Only the fixed drain
        # supplies the low time after its terminating high.
        data = burst(rows, tail=201) + burst([row(*fields)] * 3, tail=0)
        assert run_rx(data) == [reading(*fields)] * 2
        assert run_rx(b"\0" * 500) == []

    def test_rejections(self):
        fields = (0, 0, 1, 0)
        p = row(*fields)
        corrupt = p[:12] + "1" + p[13:]
        cases = [[p, p], [p, p], [p, p, row(1, 0, 1, 0)], [corrupt] * 3,
                 [p[:-1]] * 3, [p + "001"] * 3,
                 [row(*fields, constant=14)] * 3, [row(*fields, reserved=1)] * 3]
        assert run_rx(b"".join(burst(case) for case in cases)) == []
        assert run_rx(burst([p] * 3)) == [reading(*fields)]


if __name__ == "__main__":
    start = perf_counter()
    result = unittest.main(exit=False, verbosity=2).result
    print(f"Elapsed {perf_counter() - start:.3f} s")
    raise SystemExit(not result.wasSuccessful())
