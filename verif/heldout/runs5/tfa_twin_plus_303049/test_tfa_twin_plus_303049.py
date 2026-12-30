"""pytest tests. Also runnable directly with Python's standard library."""
from hashlib import sha256
from itertools import groupby
from unittest import TestCase, main

from mimic import regs as R
from mimic.sim import Sim

import driver


def lsb(n, width):
    return format(n & ((1 << width) - 1), f"0{width}b")[::-1]


def with_sum(body):
    assert len(body) == 32
    total = sum(int(body[i:i + 4][::-1], 2) for i in range(0, 32, 4))
    return body + lsb(total, 4)


def encode(sensor, channel, ok, tenths, rh):
    body = (lsb(sensor, 4) + format(channel, "02b") + lsb(sensor >> 4, 2)
            + str(1 - ok) + "000" + lsb(tenths, 12) + lsb(rh + 28, 7) + "1")
    return with_sum(body)


def expected(sensor, channel, ok, tenths, rh):
    return dict(model="TFA-TwinPlus", id=sensor, channel=channel, battery_ok=ok,
                temperature_C=tenths / 10, humidity=rh, mic="CHECKSUM")


def times(rows):
    for i, row in enumerate(rows):
        if i:
            yield 500, 8000
        for bit in row:
            yield 500, 4000 if bit == "1" else 2000
    yield 500, 50000


def waveform(*rows, jitter=False):
    samples = bytearray()
    for i, (mark, space) in enumerate(times(rows)):
        if jitter:
            mark += (-100, 125, 0)[i % 3]
            space += (375, -375, 250, -250)[i % 4]
        for level, duration in [(1, mark), (0, space)]:
            samples.extend([level] * round(duration * driver.RX_HZ / 1e6))
    return samples


def record(sim):
    """Observe TX at the boundary only. Keep the last space and both copies."""
    assert len(sim.out) == len(sim.inp) == len(sim.oe) == len(sim.pc)
    assert not any(sim.inp)
    first = sim.out.index(1)
    enabled = sim.oe.index(1)
    assert 0 < enabled < first
    assert not any(sim.oe[:enabled]) and all(e == 1 for e in sim.oe[enabled:])
    assert not any(sim.out[:first]) and all(v in (0, 1) for v in sim.out)
    spans = [(key, len(list(group))) for key, group in groupby(sim.line(0)[first:])]
    assert [k for k, _ in spans] == [1, 0] * 74
    edges = [first]
    for _, count in spans:
        edges.append(edges[-1] + count)
    us = [round(n * 1_000_000 / driver.TX_HZ) for n in edges]
    durations = [b - a for a, b in zip(us, us[1:])]
    assert all(1 <= n <= 100_000 for n in durations)
    assert all(n * driver.TX_HZ == ticks * 1_000_000
               for n, (_, ticks) in zip(durations, spans))
    pairs = list(zip(durations[::2], durations[1::2]))
    assert all(m == 500 for m, _ in pairs)
    assert pairs[36] == (500, 8000) and pairs[73] == (500, 50000)
    assert pairs[:36] == pairs[37:73]
    row = "".join({2000: "0", 4000: "1"}[space] for _, space in pairs[:36])
    assert "1" in row and len(row) == 36
    return pairs, row, first, enabled


def read_local(samples, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0))
    driver.arm(sim, wrong)
    setup = len(sim.out)
    source = iter(samples)
    answer = driver.receive(sim, len(samples))
    assert len(sim.out) == setup + len(samples) + driver.DRAIN
    assert not any(sim.oe) and not any(sim.out)
    assert sim.inp[:setup] == [0] * setup
    assert bytes(sim.inp[setup:setup+len(samples)]) == samples
    assert not any(sim.inp[setup+len(samples):])
    print("RX", wrong, setup, len(samples), len(sim.out), answer)
    return answer


class TestTwinPlus(TestCase):
    def test_configuration_and_faults(self):
        for rx in [False, True]:
            sim = Sim()
            if rx:
                driver.arm(sim)
            else:
                sim = driver.send(25)
            for address in [R.STORE_BANK, R.PIO_COMPAT, R.INPUT_SYNC_BYPASS, R.SYSCFG]:
                self.assertEqual(sim.bus.read(address), 0)
            for sm in range(4 if rx else 3):
                self.assertEqual(sim.bus.read(R.sm_reg(sm, R.SM_CLKDIV)), 65536)
        programs = driver._programs()
        for fault, change in [("tx", ("repeat_sum", 2)), ("rx", ("fields", 11))]:
            changed = driver._programs(fault)
            self.assertEqual(programs.keys(), changed.keys())
            diff = [(name, i) for name, p in programs.items()
                    for i, w in enumerate(p.instructions)
                    if w != changed[name].instructions[i]]
            self.assertEqual(diff, [change])
            for name, p in programs.items():
                self.assertEqual(len(p.instructions), len(changed[name].instructions))
                self.assertLessEqual(len(p.instructions), 32)

    def test_send(self):
        ids = [1 + int.from_bytes(sha256(f"5:tfa_twin_plus_303049:{i}".encode()).digest(),
                                  "big") % 63 for i in range(3)]
        self.assertEqual(ids, [25, 32, 23])
        for value in ids:
            intended = encode(value, 2, 1, -123, 57)
            reference = list(times([intended, intended]))
            for wrong in [False, True]:
                sim = driver.send(value, wrong)
                pairs, row, first, enabled = record(sim)
                print("TX", value, wrong, enabled, first, len(sim.out), row)
                self.assertEqual(pairs == reference, not wrong)
                self.assertEqual(row[:32], intended[:32])
                self.assertEqual(row == with_sum(row[:32]), not wrong)
                sent = int(row[32:][::-1], 2)
                self.assertEqual(sent, (int(intended[32:][::-1], 2) - wrong) % 16)

    def test_roundtrip(self):
        # Repeat each TX sample twice for RX. Include every setup and idle clock.
        self.assertEqual(driver.RX_HZ, 2 * driver.TX_HZ)
        for value in (25, 32, 23):
            target = [expected(value, 2, 1, -123, 57)]
            for wrong in [False, True]:
                sim = driver.send(value, wrong)
                samples = bytes(level for v in sim.line(0) for level in (v, v))
                actual = read_local(samples)
                self.assertEqual(actual == target, not wrong)
                if wrong:
                    self.assertEqual(actual, [])

    def test_receive(self):
        for fields in [(1, 0, 0, -512, 0), (46, 3, 1, 0, 99), (63, 1, 0, 511, 51)]:
            row = encode(*fields)
            samples = waveform(row, row)
            target = [expected(*fields)]
            for wrong in [False, True]:
                result = read_local(samples, wrong)
                self.assertEqual(result == target, not wrong)
                self.assertEqual(result, [dict(target[0], battery_ok=fields[2] ^ wrong)])

    def test_sign_and_repeats(self):
        # Bit 10 alone set in the sign group still means negative.
        a = (35, 2, 1, -1, 41)
        b = (16, 1, 0, 205, 68)
        raw = encode(*a)
        row = with_sum(raw[:21] + "010" + raw[24:32])
        other = encode(*b)
        packet = waveform(row, row, row, jitter=True)
        # End immediately after the terminal mark. The drain supplies low.
        samples = packet * 2 + waveform(other, other)[:-1600]
        self.assertEqual(read_local(samples), [expected(*a), expected(*a), expected(*b)])

    def test_reject_and_recover(self):
        a = (25, 2, 1, -123, 57)
        row = encode(*a)
        other = encode(32, 2, 1, -123, 57)
        bad_sum = row[:-1] + str(1 - int(row[-1]))
        reserved = with_sum(row[:9] + "100" + row[12:32])
        fixed = with_sum(row[:31] + "0")
        invalid = [bad_sum, reserved, fixed, "0" * 36, row[:25], row[:35], row + "0"]
        samples = bytearray()
        for bad in invalid:
            samples += waveform(bad, bad)
        samples += waveform(row, other) + waveform(row) + waveform(row)
        self.assertEqual(read_local(samples), [])
        self.assertEqual(read_local(waveform(row, bad_sum, row)), [expected(*a)])


if __name__ == "__main__":
    main(verbosity=2)
