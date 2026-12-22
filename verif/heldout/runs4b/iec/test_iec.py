"""Run both endpoints on separate pads of the same frozen Mimic."""
import hashlib
import os
from pathlib import Path
import subprocess

import pytest

from mimic.sim import Sim
from driver import result, start


def cases():
    values = []
    i = 0
    while len(values) < 3:
        digest = hashlib.sha256(f"4b:iec:{i}".encode()).digest()
        value = int.from_bytes(digest, "big") % 256
        if value not in values:
            values.append(value)
        i += 1
    return values


def capture(rate, value, mutate):
    def pads():
        # External jumpers 0-4, 1-5, 2-6 and 3-7 with ideal pull-ups.
        # The simulation records these exact samples at the input of each clock.
        oe = sim.model.pads_oe
        assert not (oe & sim.model.pads_out), "push-pull high"
        bus = ~(oe | (oe >> 4)) & 15
        return bus | (bus << 4)

    sim = Sim(pads=pads, spi=True, clk_per_bit=8)
    start(sim.host, rate, value, mutate)
    sim.run(4400 * (rate // 1_000_000))
    received = result(sim.host)
    samples = bytes(v & 15 for v in sim.inp)
    # sim.oe is recorded after the clock, sim.inp just before it.
    directions = bytes([0, *sim.oe[:-1]])
    assert len(samples) == len(directions) == sim.model.cycle
    return samples, directions, received


def changes(trace, mask):
    return [i for i in range(1, len(trace)) if (trace[i - 1] ^ trace[i]) & mask]


def check_pads(samples, oe, rate, byte):
    us = rate // 1_000_000
    assert samples[0] == samples[-1] == 15
    for level, drive in zip(samples, oe):
        assert drive & ~0x17 == 0  # only controller 0..2, listener 4
        assert drive & 0x11 != 0x11  # even their DATA enables never overlap
        assert level == 15 ^ ((drive & 7) | (drive >> 4))
    atn, release = changes(samples, 4)
    clocks = changes(samples, 2)
    # Initial assertion, three groups of (ready pair + eight bit pairs),
    # and a single final release. Every CLK edge must be accounted for.
    assert clocks[0] == atn and len(clocks) == 1 + 3 * 18 + 1
    attention, r1, a1, r2, a2, r3, eoi, resume, a3, idle = changes(oe, 16)
    assert 0 < attention - atn <= 1000 * us
    assert atn > 0 and idle < len(samples) - 1
    assert a2 + 20 * us <= release
    assert clocks[-1] >= a3 + 100 * us and clocks[-1] < idle

    spans = []
    cursor = 0
    frames = ((0x28, attention, r1, a1), (0x61, a1, r2, a2), (byte, a2, r3, a3))
    for i, (expected, previous, ready, ack) in enumerate(frames):
        begin = 1 + 18 * i
        offer, first, *bits = clocks[begin:begin + 18]
        end = bits[-1]
        assert previous < offer <= ready < first
        if i:
            assert offer - previous >= 100 * us
        if i < 2:
            assert end < release
            assert 40 * us <= first - ready <= 200 * us
        else:
            assert release < offer
            assert 200 * us < eoi - ready <= 250 * us
            assert resume - eoi >= 60 * us
            assert resume < first < ready + 512 * us
        assert 0 < ack - end <= 1000 * us
        spans.append((ready, end))

        # Exhaustively account for controller DATA ownership. Bit b may
        # change 10 us into CLK low and must last through the entire high.
        assert not any(d & 1 for d in oe[cursor:first + 10 * us])
        low = first
        for b, (high, fall) in enumerate(zip(bits[::2], bits[1::2])):
            placed = low + 10 * us
            assert 60 * us <= high - placed <= high - low <= 70 * us
            assert fall - high >= 60 * us
            pulled = 1 - ((expected >> b) & 1)
            assert all((d & 1) == pulled for d in oe[placed:fall + 10 * us])
            low = fall
        cursor = end + 10 * us
        assert cursor < ack
    assert not any(d & 1 for d in oe[cursor:])
    return spans


def judge(stem, samples, rate):
    root = Path(os.environ["CAPTURE_DIR"])
    path = root / (stem + ".bin")
    path.write_bytes(samples)
    with path.open("rb") as stream:
        run = subprocess.run(
            [root / "capture4", os.environ["DECODERS"], "iec", "iec", str(rate)],
            stdin=stream, capture_output=True, check=True, timeout=60,
        )
    path.with_suffix(".tsv").write_bytes(run.stdout)
    path.with_suffix(".stderr").write_bytes(run.stderr)
    print(stem, len(samples), hashlib.sha256(samples).hexdigest())
    print(run.stdout.decode("ascii"), end="")
    return [line.split("\t") for line in run.stdout.decode("ascii").splitlines()]


def compare(rows, spans, expected):
    assert len(rows) == 9
    for i, (start_sample, end_sample) in enumerate(spans):
        raw, label, flag = rows[3 * i:3 * i + 3]
        for cls, row in enumerate((raw, label, flag)):
            assert row[:3] == [str(start_sample), str(end_sample), str(cls)]
        if i < 2:
            assert raw[3:] == [("28", "61")[i]]
            assert label[3:] == [("L8", "R1")[i]]
            assert flag[3:] == [" "]
        else:
            assert flag[3:] == ["EOI"]
            assert raw[3:] == [f"{expected:02X}"], "decoded payload mismatch"


@pytest.mark.parametrize("rate", [40_000_000, 48_000_000])
@pytest.mark.parametrize("value", cases())
@pytest.mark.parametrize("mutate", [False, True], ids=["correct", "wrong"])
def test_iec(rate, value, mutate):
    stem = f"{rate}-{value:02X}-{'wrong' if mutate else 'correct'}"
    samples, oe, received = capture(rate, value, mutate)
    rows = judge(stem, samples, rate)
    transmitted = value ^ (0xFF if mutate else 0)
    spans = check_pads(samples, oe, rate, transmitted)
    if mutate:
        with pytest.raises(AssertionError, match="decoded payload mismatch"):
            compare(rows, spans, value)
        # Require a valid *different reading* with all three frames intact.
        compare(rows, spans, transmitted)
    else:
        compare(rows, spans, value)
    assert received == (0x6128, transmitted)
