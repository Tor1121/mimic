"""Offline pytest tests. Also runnable as a plain Python file."""
import hashlib
from itertools import groupby
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "sw")]

from mimic.sim import Sim
from mimic import regs
import driver

MODEL = "Missil-ML0757"


def test_tx():
    ids = []
    i = 0
    while len(ids) < 3:
        digest = hashlib.sha256(f"5:missil_ml0757:{i}".encode()).digest()
        value = 1 + int.from_bytes(digest, "big") % 63
        if value not in ids:
            ids.append(value)
        i += 1
    assert ids == [59, 22, 61]
    for value in ids:
        expected = [dict(model=MODEL, id=value, battery_ok=1, temperature_C=21.6)]
        for wrong in (False, True):
            sim = driver.send(value, wrong)
            result = inspect_tx(sim)
            print("TX", value, wrong, len(sim.out), result, flush=True)
            assert (result == expected) == (not wrong)
            if wrong:
                assert result == [dict(expected[0], temperature_C=0.0)]


def inspect_tx(sim):
    """Check every clock, then independently decode the generated row fields."""
    assert driver.TX_HZ == 40000
    n = len(sim.out)
    assert len(sim.oe) == len(sim.pc) == len(sim.inp) == n
    assert not any(sim.inp)
    assert sim.oe == [0] * 201 + [1] * (n - 201)
    assert sim.out == sim.line(0)
    runs = [(level, len(list(g))) for level, g in groupby(sim.line(0))]
    assert runs.pop(0) == (0, 213)
    assert len(runs) == 2 * 370
    gaps = []
    for (mark, high), (space, low) in zip(runs[::2], runs[1::2]):
        assert (mark, high * 25, space) == (1, 500, 0)
        gaps.append(low * 25)
    assert gaps.pop() == 50000
    rows = []
    for offset in range(0, len(gaps), 41):
        assert gaps[offset] == 3500
        bits = "".join({975: "0", 1950: "1"}[g] for g in gaps[offset+1:offset+41])
        assert len(bits) == 40
        rows.append(bytes.fromhex(f"{int(bits, 2):010x}"))
    assert len(rows) == 9 and len(set(rows)) == 1
    identifier, flags, hi, lo, end = rows[0]
    assert flags == 0 and (lo & 15) == 0 and end == 15
    raw = hi * 16 + (lo >> 4)
    if raw >= 2048:
        raw -= 4096
    return [dict(model=MODEL, id=identifier, battery_ok=1, temperature_C=raw / 10)]


def row(identifier, flags, first, second=0, trailer=15):
    return f"{identifier:08b}{flags:08b}{first & 4095:012b}{second:08b}{trailer:04b}"


def burst(rows, *, jitter=0, end=4000):
    """Independently authored RX stimuli in 12.5 us clocks, including boundaries."""
    samples = bytearray()

    def pair(low):
        samples.extend(b"\x01" * 40)
        samples.extend(b"\x00" * low)

    for bits in rows:
        pair(280)
        for i, bit in enumerate(bits):
            nominal = {"0": 78, "1": 156, "?": 120}[bit]
            pair(nominal + (-jitter if i % 2 else jitter))
    pair(end)
    return samples


def run_rx(signal, wrong=False):
    assert driver.RX_HZ == 80000
    stream = iter(())
    sim = Sim(store=True, pads=lambda: next(stream, 0))
    driver.arm(sim, wrong)
    start = len(sim.oe)
    stream = iter(signal)
    result = driver.receive(sim, len(signal))
    assert start == 983
    assert len(sim.oe) == start + len(signal) + 4096
    assert not any(sim.oe) and not any(sim.out)
    assert sim.bus.read(regs.FLEVEL) == 0
    assert sim.bus.read(regs.IRQ) == 0
    assert sim.bus.read(regs.FDEBUG) & 0xf00fff0b == 0
    print("RX", wrong, len(signal), result, flush=True)
    return result


def test_rx():
    temp = row(198, 128, -73)
    rain = row(7, 4, 4095, 192)
    ordinary = row(90, 132, 201, 17)
    other = row(90, 132, 201, 18)
    cases = [
        (burst([temp] * 9),
         [dict(model=MODEL, id=198, battery_ok=0, temperature_C=-7.3)]),
        (burst([rain] * 9, jitter=8),
         [dict(model=MODEL, id=7, battery_ok=1, rain_mm=1842.75, wind_avg_km_h=2.8)]),
        (burst([other, ordinary] * 4 + [ordinary], end=0),
         [dict(model=MODEL, id=90, battery_ok=0, rain_mm=90.45, wind_avg_km_h=26.6)]),
    ]
    for signal, expected in cases:
        for wrong in (False, True):
            result = run_rx(signal, wrong)
            assert (result == expected) == (not wrong)
            if wrong:
                assert result == [dict(expected[0], battery_ok=1 - expected[0]["battery_ok"])]


def test_order_and_rearm():
    a = burst([row(8, 4, 0, 0)] * 5)
    b = burst([row(8, 4, 1, 128)] * 5)
    c = burst([row(255, 0, -2048)] * 5)
    calm = dict(model=MODEL, id=8, battery_ok=1, rain_mm=0.0, wind_avg_km_h=0.0)
    assert run_rx(a + a + b + c) == [
        calm, calm, dict(calm, rain_mm=0.45, wind_avg_km_h=1.4),
        dict(model=MODEL, id=255, battery_ok=1, temperature_C=-204.8)]


def test_rejections():
    a = row(33, 4, 21, 192)
    # Four good rows. Every remaining row differs or is malformed.
    invalid = [a[:-1], a + "0", "?" + a[1:], a[:-1] + "0", row(33, 5, 21, 192)]
    assert run_rx(burst([a] * 4 + invalid) + burst([a] * 4)
                  + burst([a[:-1] + "0"] * 9)) == []


def test_late_candidate():
    # Four distinct distractors ahead of the actual five-way match.
    good = row(66, 0, 2047)
    others = [row(67, 0, 2047), row(66, 0, 2046), row(66, 0, 2047, 1),
              row(66, 1, 2047)]
    assert run_rx(burst(others + [good] * 5, end=0)) == [
        dict(model=MODEL, id=66, battery_ok=1, temperature_C=204.7)]


def test_gap_edges_and_distinct_keys():
    # One clock outside either end of each data window, or at gap_limit.
    # Each altered gap replaces the first data space after a separator.
    a = row(17, 0, 111)
    bad = bytearray()
    for clocks in (69, 87, 147, 165, 200):
        part = burst([a], end=0)
        part[360:438] = bytes(clocks)
        bad.extend(part[:-40])
    distinct = [row(1, 4, 0, w) for w in range(9)]
    assert run_rx(bad + burst([a] * 4) + burst(distinct)) == []


if __name__ == "__main__":
    for test in (test_tx, test_rx, test_order_and_rearm, test_rejections,
                 test_late_candidate, test_gap_edges_and_distinct_keys):
        test()
        print(test.__name__, "passed", flush=True)
