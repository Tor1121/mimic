"""Check up to four independent remainders without draining any data bytes."""
import random

import pytest

from check_both import flip, FIRST, SECOND
from mimic.sim import Sim
from monitors import Monitors
from test_modbus import crc16, Line


def run(cycles, *, spi=False):
    lines = [Line() for _ in cycles]

    def pins():
        return sum(line.level() << (k + 4) for k, line in enumerate(lines))

    sim = Sim(pads=pins, spi=spi)
    device = Monitors(sim.host, [(i + 4, step) for i, step in enumerate(cycles)])
    s = random.Random(314)
    sim.run(3 * max(cycles))
    expected = []
    for i, (line, duration) in enumerate(zip(lines, cycles)):
        expected.append([])
        body = SECOND if i % 2 else FIRST
        pos = [None, i, 8 + i, 23 - i, 31 + i, 48 + i, 63 - i, None]
        for j, fault in enumerate(pos):
            frame = body if j == 0 else s.randbytes(len(body))
            raw = flip(frame + crc16(frame), fault)
            line.frame(raw[:-2], raw[-2:], bit=duration)
            rem = int.from_bytes(crc16(raw), "little")
            assert (fault is None) == (rem == 0)
            expected[-1].append(rem)
    # Exactly eight frames per line. No host reads until they have all ended.
    sim.run(max(line.left() for line in lines) + 10)
    assert device.poll() == expected
    assert device.poll() == [[] for _ in cycles]
    return expected


@pytest.mark.parametrize("spi", [False, True])
def test_simultaneous(spi):
    results = run([32] * 4, spi=spi)
    assert len({row[1] for row in results}) == 4


def test_different_baud_rates():
    run([32, 39, 47, 93])


def test_every_fold_of_a_long_frame():
    s = random.Random(38)
    channels = [Line() for _ in range(4)]
    sim = Sim(pads=lambda: sum(l.level() << i for i, l in enumerate(channels)))
    monitor = Monitors(sim.host, [(k, 32) for k in range(4)])
    sim.run(64)
    expected = []
    for port, line in enumerate(channels):
        raw = s.randbytes(256)
        if port == 0:
            raw = raw[:-2] + crc16(raw[:-2])
        line.frame(raw[:-2], raw[-2:])
        expected.append([int.from_bytes(crc16(raw), "little")])
    sim.run(channels[0].left() + 32)
    assert monitor.poll() == expected
    assert len({row[0] for row in expected}) == 4


def test_only_eight_results_fit():
    line = Line()
    sim = Sim(pads=line.level)
    monitor = Monitors(sim.host, [(0, 32)])
    sim.run(64)
    for _ in range(9):
        line.frame(SECOND)
    sim.run(line.left() + 32)
    with pytest.raises(BufferError):
        monitor.poll()
    with pytest.raises(RuntimeError):
        monitor.poll()


def test_invalid_requests():
    sim = Sim()
    for ports in [[], [(k, 32) for k in range(5)], [(0, 32), (0, 40)],
                  [(16, 32)], [(0, 31)], [(1, 32 * 65536)]]:
        with pytest.raises(ValueError):
            Monitors(sim.host, ports)
    assert not sim.out
