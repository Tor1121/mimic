"""The registered caliper judge and independent checks of ShumaTech Figs. 4–7."""
import os
from pathlib import Path
import random
import sys

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(HERE), str(SW), str(SW / "tests")]

from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode, pack

from driver import Caliper, Readout


SOURCE = (HERE / "caliper.pio").read_text()
PROGRAMS = assemble(SOURCE)
HZ = 40_000_000
JUDGE = "caliper:clk=0:data=1"
rng = random.Random(0xCA11)
PAIRS = [(rng.randrange(-100_000, 100_000), rng.randrange(-100_000, 100_000))
         for _ in range(3)]


def capture(pair, program=PROGRAMS["caliper"]):
    sim = Sim(spi=True)
    Caliper(sim.host, 0, program, 1, 0, *pair, fast=True)
    sim.run(33_000)
    return pack(sim.line(0), sim.line(1))


def edges(wave, level):
    return [i for i in range(1, len(wave))
            if wave[i] & 1 == level and wave[i - 1] & 1 != level]


def check_frame(wave, pair):
    rises, falls = edges(wave, 1), edges(wave, 0)
    assert len(rises) == len(falls) == 49
    # Clock is low between readings. 48 sampling falls and one return to idle.
    assert wave[0] == wave[-1] == 0
    for i, (rise, fall) in enumerate(zip(rises, falls)):
        high_clocks = {0: 2222, 24: 4444, 48: 2222}.get(i, 222)
        assert high_clocks <= fall - rise <= high_clocks + 1
        if i < 48:
            assert 222 <= rises[i + 1] - fall <= 223
            if i % 24:
                assert 444 <= fall - falls[i - 1] <= 445
            # Stable from 4 us before the fall through the low half-cycle.
            bit = (pair[i // 24] >> (i % 24)) & 1
            assert all(v >> 1 == bit for v in wave[fall - 160:rises[i + 1]])


@pytest.fixture(scope="module", params=PAIRS)
def reading(request):
    return request.param, capture(request.param)


def test_pads(reading):
    pair, wave = reading
    check_frame(wave, pair)
    # A supplementary raw shift check, not the registered judge.
    words = decode(wave, HZ, "spi:clk=0:mosi=1:cpol=0:cpha=1:bitorder=lsb-first:wordsize=24",
                   "spi=mosi-data", channels=2)
    assert [int(w, 16) for w in words] == [v & 0xffffff for v in pair]


def agrees(lines, pair):
    if len(lines) != 2:
        return False
    for line, counts in zip(lines, pair):
        if line.endswith("mm"):
            inches = float(line[:-2]) / 25.4
        elif line.endswith("in"):
            inches = float(line[:-2])
        else:
            return False
        if abs(inches - counts / 20480) > 0.0005:
            return False
    return True


class MeasurementMismatch(AssertionError):
    pass


@pytest.mark.xfail(strict=True, raises=MeasurementMismatch,
                   reason="71f4514 reports different distances for the two-word scale")
def test_caliper_measurements(reading):
    pair, wave = reading
    lines = decode(wave, HZ, JUDGE, channels=2)
    print(pair, lines)
    assert len(lines) == 2 and all(s.endswith(("mm", "in")) for s in lines)
    if not agrees(lines, pair):
        raise MeasurementMismatch(pair, lines)


def test_distinct_positions_give_identical_annotations():
    wave = capture((20480, -20480))
    check_frame(wave, (20480, -20480))
    other = capture((53248, -20480))  # 2.6 inches instead of one
    check_frame(other, (53248, -20480))
    assert wave != other
    assert decode(wave, HZ, JUDGE, channels=2) == decode(other, HZ, JUDGE, channels=2)
    assert decode(wave, HZ, JUDGE, channels=2) == ["409.6mm", "-12.288in"]
    assert decode(wave, HZ, JUDGE + ":unit=inch", channels=2) == ["16.126in", "-12.288in"]


def test_broken_program():
    # Consume two bits per OUT on a one-bit pad. Both loops now end early.
    bad = assemble(SOURCE.replace("out pins, 1", "out pins, 2"))["caliper"]
    pair = PAIRS[0]
    wave = capture(pair, bad)
    assert len(edges(wave, 0)) == 25
    lines = decode(wave, HZ, JUDGE, channels=2)
    print("broken", lines)
    assert len(lines) == 1 and not agrees(lines, pair)
    with pytest.raises(AssertionError):
        check_frame(wave, pair)


def test_readout(reading):
    pair, wave = reading
    # Replay a truncated frame, long idle, then a complete reading. Corrupt
    # one of the three samples at each bit, alternating which one gets hit.
    noisy = wave.copy()
    falls = edges(wave, 0)
    for i, fall in enumerate(falls[:48]):
        start = fall + 16 + 40 * (i % 3)
        for j in range(start, start + 32):
            noisy[j] ^= 2
    stimulus = wave[:falls[30]] + [0] * 7000 + noisy
    sim = Sim()
    reader = Readout(sim.host, 1, PROGRAMS["caliper_rx"], 0)
    sim.run(7000)
    for value in stimulus:
        # Receiver expects DATA on pad 0, CLK on pad 1.
        sim.pads_in = (value >> 1) | ((value & 1) << 1)
        sim.run(1)
    assert reader.read() == pair
    assert reader.read() is None


@pytest.mark.parametrize("fast", [True, False])
def test_cadence(fast):
    # Exercise the real 40 MHz clock in fast mode. Optionally run all
    # 12 million clocks of normal mode as well. Bound Sim's trace memory.
    hz = HZ if fast or os.getenv("CALIPER_40MHZ") else 720_000
    period = hz * (0.020 if fast else 0.300)
    sim = Sim()
    tx = Caliper(sim.host, 0, PROGRAMS["caliper"], 1, 0, *PAIRS[0], fast=fast, clk_hz=hz)
    if fast:
        tx.queue(*PAIRS[1])
    # Leave just half an update waiting when the last reading starts.
    sim.host.put(0, 123)
    samples = bytearray()
    remaining = round(period * (2 if fast else 1) + hz * 0.001)
    while remaining:
        chunk = min(remaining, 100_000)
        sim.run(chunk)
        samples.extend(sim.out)
        for trace in (sim.out, sim.oe, sim.inp, sim.pc):
            trace.clear()
        remaining -= chunk
    starts = edges(samples, 1)[::49]
    assert len(starts) == (3 if fast else 2)
    for a, b in zip(starts, starts[1:]):
        assert abs(b - a - period) <= period * 0.00002 + 1
    expected = [PAIRS[0], PAIRS[1], PAIRS[1]] if fast else [PAIRS[0]] * 2
    for start, pair in zip(starts, expected):
        frame = samples[start - 1:start + round(hz * 0.0008)]
        falls = edges(frame, 0)
        assert len(falls) == 49
        assert [frame[f] >> 1 for f in falls[:48]] == [
            (v >> i) & 1 for v in pair for i in range(24)]
