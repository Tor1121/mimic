"""The send checks run on the frozen chip as well as on the 48 MHz receiver."""
import random

import pytest

from line48 import sample_frame
from mimic.sim import Sim
from paced import Paced48


def bursts(sim, start):
    values = []
    for i in range(start, len(sim.out)):
        direction = (sim.oe[i] >> 4) & 3
        assert direction in (0, 3)
        if direction:
            values.append((sim.out[i] >> 4) & 3)
        elif values:
            yield i - len(values), values
            values = []
    assert not values


def decode(wave):
    # Both lines are low for the two clocks between enabling and the first OUT.
    assert wave[:2] == [0, 0] and wave[2] in (1, 2)
    return sample_frame(wave[1:])


def check_size(size):
    sim = Sim()
    tx = Paced48(sim.host, 4, pulse_ticks=None)
    sim.run(size % 24)
    raw = random.Random(48 + size).randbytes(size)
    expected = raw.ljust(60, b"\0")
    guard = 1024 - (len(expected) + 13) // 2 - 1
    sim.host.store_write(guard, [0xBB51])
    start = len(sim.out)
    assert tx.send(raw) == expected
    sim.run((len(expected) + 12) * 39 + 128)
    assert tx.sent() and sim.host.stream_left() == (0, False)
    assert sim.host.store_read(guard, 1) == [0xBB51]
    (_, wave), = bursts(sim, start)
    assert decode(wave) == expected


@pytest.mark.parametrize("size", [0, 59, 60, 61, 62, 63, 64, 513, 514, 515, 1513, 1514])
def test_boundaries(size):
    check_size(size)


def test_repeated_frames_and_gap():
    sim = Sim()
    tx = Paced48(sim.host, 4, pulse_ticks=None)
    assert tx.sent()
    with pytest.raises(RuntimeError, match="only sends"):
        tx.listen()
    with pytest.raises(ValueError, match="1514"):
        tx.send(bytes(1515))
    start = len(sim.out)
    frames = [bytes([size]) * size for size in range(60, 84)]
    for frame in frames:
        assert tx.send(frame) == frame
    sim.run(4200)
    assert tx.sent()
    seen = list(bursts(sim, start))
    assert [decode(wave) for _, wave in seen] == frames
    for (t, wave), (then, _) in zip(seen, seen[1:]):
        assert then - t - len(wave) >= 461


def test_stop_the_marks_mid_frame():
    sim = Sim()
    tx = Paced48(sim.host, 4, pulse_ticks=None)
    start = len(sim.out)
    tx.send(bytes(range(120)))
    sim.run(1000)
    assert (sim.oe[-1] >> 4) & 3 == 3
    sim.host.set_enabled(0b0010, False)
    sim.run(6000)
    assert tx.sent()
    (_, bad), = bursts(sim, start)
    # The same bits still go out, but now the half-bit boundaries drift.
    assert len(bad) > (120 + 12) * 8 * 4.8 + 100
    with pytest.raises(AssertionError):
        decode(bad)


def test_default_pulse():
    sim = Sim()
    Paced48(sim.host, 4)
    start = len(sim.out)
    sim.run(768100)
    (at, wave), = bursts(sim, start)
    assert 768000 <= at - start < 768064
    assert wave == [1] * 5
