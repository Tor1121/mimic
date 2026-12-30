"""Pytest tests, also runnable as a plain Python script. Synthetic signals only."""

from hashlib import sha256
from itertools import groupby
from time import perf_counter

import driver
from mimic import regs as R
from mimic.asm import assemble
from mimic.sim import Sim


IDS = (44, 56, 23)


def intended(sensor):
    return [dict(model="Hyundai-WS", id=sensor, battery_ok=1, button=0,
                 channel=3, temperature_C=-5.7)]


def test_inputs_and_programs():
    seeds = []
    i = 0
    while len(seeds) < 3:
        digest = sha256(f"5:wssensor:{i}".encode()).digest()
        value = 1 + int.from_bytes(digest, "big") % 63
        if value not in seeds:
            seeds.append(value)
        i += 1
    assert tuple(seeds) == IDS
    assert driver.TX_HZ == driver.RX_HZ == 125_000
    programs = assemble(driver._SOURCE)
    assert {k: len(v.instructions) for k, v in programs.items()} == {
        "weather_tx": 32, "gaps": 24, "rows": 31, "readings": 30,
        "append_row": 28, "scan_rows": 26,
    }
    assert programs["rows"].public == dict(short_symbol=0, long_symbol=4,
                                           new_burst=7, row_end=12)


def inspect_tx(sim):
    # Work only from retained external samples. Verify every clock of setup,
    # OE and final idle too. Edge times are already integral microseconds.
    n = len(sim.out)
    assert len(sim.pc) == len(sim.inp) == len(sim.oe) == n
    assert not any(sim.inp)
    assert sim.oe == [0] * 132 + [1] * (n - 132)
    line = sim.line(0)
    assert sim.out == line
    runs = [(level, 8 * sum(1 for _ in group)) for level, group in groupby(line)]
    assert runs.pop(0) == (0, 156 * 8)
    assert len(runs) == 2 * 575
    assert all(1 <= width <= 100_000 for _, width in runs)
    assert runs[::2] == [(1, 224)] * 575
    spaces = [duration for level, duration in runs[1::2] if level == 0]
    assert spaces[24::25] == [4016] * 22 + [50_000]
    bit = {1032: "0", 1992: "1"}
    rows = ["".join(bit[v] for v in spaces[i:i+24]) for i in range(0, 575, 25)]
    assert len(rows) == 23 and len(set(rows)) == 1 and set(rows[0]) == {"0", "1"}
    row = rows[0]
    temperature = int(row[:12], 2) - (4096 if row[0] == "1" else 0)
    return [dict(model="Hyundai-WS", temperature_C=temperature / 10,
                 battery_ok=int(row[12]), button=int(row[13]),
                 channel=1 + int(row[14:16], 2), id=int(row[16:], 2))]


def test_send():
    for sensor in IDS:
        for wrong in (False, True):
            sim = driver.send(sensor, wrong)
            observed = inspect_tx(sim)
            print("TX", sensor, wrong, len(sim.out), observed, flush=True)
            assert (observed == intended(sensor)) == (not wrong)
            assert observed == [dict(intended(sensor)[0], battery_ok=int(not wrong))]


def waveform(rows, *, mark=28, short=129, long=249, sep=502, tail=6250):
    """Independent artificial pad stimulus in clocks, accepting malformed rows too."""
    high = b"\x01" * mark
    pairs = {"0": high + bytes(short), "1": high + bytes(long)}
    encoded = [b"".join(pairs[b] for b in row) for row in rows]
    return (high + bytes(sep)).join(encoded) + high + bytes(tail)


def observe(signal, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0))
    driver.arm(sim, wrong)
    assert len(sim.out) == 602
    source = iter(signal)
    results = driver.receive(sim, len(signal))
    assert len(sim.out) == 602 + len(signal) + 4096
    assert not any(sim.oe) and not any(sim.out)
    assert bytes(sim.inp) == bytes(602) + signal + bytes(4096)
    # Post-case diagnostics outside the driver and measured interval.
    assert sim.bus.read(R.STORE_BANK) == 9
    assert sim.bus.read(R.PIO_COMPAT) == sim.bus.read(R.INPUT_SYNC_BYPASS) == 0
    assert sim.bus.read(R.FDEBUG) & 0xF0FFFFFF == 0
    assert sim.bus.read(R.FLEVEL) == sim.host.page_busy() == 0
    return results


def test_receive():
    for sensor in IDS:
        signal = waveform(["1111110001111010" + format(sensor, "08b")] * 23)
        for wrong in (False, True):
            observed = observe(signal, wrong)
            print("RX", sensor, wrong, len(signal), observed, flush=True)
            assert (observed == intended(sensor)) == (not wrong)
            assert observed == [dict(intended(sensor)[0], channel=3 - int(wrong))]


def test_reject_bad_rows_and_insufficient_matches():
    a = "0111111111110111" + "11111111"
    b = "0111111111110111" + "11111110"  # low bit differs
    c = "1111111111110111" + "11111111"  # high bit differs
    invalid = ["0" * 24, "1" * 24, a[1:], "1" + a]
    signal = waveform(invalid * 4 + [a, b, c] * 3, tail=551)
    signal += waveform([a] * 3, tail=0)
    assert observe(signal) == []


def test_interleaved_matches_rearm_and_thresholds():
    a = "0111111111110111" + "11111111"
    b = "1000000000001000" + "00000000"
    c = "0000000000000101" + "10000001"
    first = dict(model="Hyundai-WS", id=255, channel=4, battery_ok=0,
                 temperature_C=204.7, button=1)
    second = dict(model="Hyundai-WS", id=0, channel=1, battery_ok=1,
                  temperature_C=-204.8, button=0)
    third = dict(model="Hyundai-WS", id=129, channel=2, battery_ok=0,
                 temperature_C=0.0, button=1)
    # Exercise the edges of the decision intervals, repeat the first
    # reading in another burst, and end the last trace exactly at mark end.
    signal = waveform([b, a, c, a, b, a, c, a], mark=19, short=187,
                      long=188, sep=301, tail=551)
    signal += waveform([a] * 4, short=125, long=250, sep=550, tail=551)
    signal += waveform([b] * 4, mark=37, short=106, long=300, tail=551)
    signal += waveform([c] * 4, tail=0)
    observed = observe(signal)
    print("RX mixed", len(signal), observed, flush=True)
    assert observed == [first, first, second, third]


if __name__ == "__main__":
    start = perf_counter()
    for test in (test_inputs_and_programs, test_send, test_receive,
                 test_reject_bad_rows_and_insufficient_matches,
                 test_interleaved_matches_rearm_and_thresholds):
        test()
        print(test.__name__, "passed", round(perf_counter() - start, 3), flush=True)
