"""Independent checksums on two wires. Each sender has its own clock."""
import random

import pytest

from mimic.sim import Sim
from test_modbus import Line, crc16
from twolines import TwoLines
from util import EXAMPLES


def link(cycles=32, spi=False):
    a, b = Line(), Line()
    sim = Sim(spi=spi, pads=lambda: (a.level() << 4) | (b.level() << 5))
    rx = TwoLines(sim.host, EXAMPLES, cycles=cycles)
    sim.run(cycles * 2)
    return sim, a, b, rx


def collect(sim, a, b, receiver, chunk=384):
    logs = [], []
    while a.left() or b.left():
        sim.run(chunk)
        for row, records in zip(logs, receiver.poll()):
            row.extend(records)
    for row, records in zip(logs, receiver.poll()):
        row.extend(records)
    return logs


def flip(data, pos):
    if pos is None:
        return data
    out = bytearray(data)
    out[pos // 8] ^= 1 << (pos % 8)
    return bytes(out)


def put(line, body, *, fault=None, bit=32, gap=0):
    raw = flip(body + crc16(body), fault)
    line.frame(raw[:-2], raw[-2:], bit=bit, gap=gap)
    return raw[:-2], crc16(raw) == bytes(2)


FIRST = bytes.fromhex("01 03 00 00 00 02")
SECOND = bytes.fromhex("11 06 00 01 00 03")


def test_live_and_independent():
    sim, a, b, rx = link()
    first, second = [], []
    for u, v in [(None, None), (9, None), (None, 16), (63, 54), (None, None)]:
        first.append(put(a, FIRST, fault=u))
        second.append(put(b, SECOND, fault=v))
    assert collect(sim, a, b, rx) == (first, second)
    assert rx.poll() == ([], [])


@pytest.mark.parametrize("bit", [31, 32, 33])
def test_pause_and_clock_difference(bit):
    sim, a, b, rx = link()
    a.quiet(1)
    b.quiet(40)
    one = [put(a, bytes(range(16)), bit=64 - bit, gap=1.5)]
    two = [put(b, bytes(reversed(range(16))), bit=bit, gap=1.5)]
    assert collect(sim, a, b, rx) == (one, two)


def test_inner_loop_and_reset_after_quiet():
    sim, a, b, rx = link()
    sim.run(10000)
    assert rx.poll() == ([], [])
    rng = random.Random(178)
    first = [put(a, rng.randbytes(n)) for n in (62, 254)]
    second = [put(b, rng.randbytes(n)) for n in (254, 62)]
    assert collect(sim, a, b, rx, 1024) == (first, second)


def test_overrun_does_not_pair_the_wrong_checksum():
    sim, a, b, rx = link()
    put(b, SECOND + bytes(4))
    sim.run(b.left() + 20)
    with pytest.raises(BufferError):
        rx.poll()
    with pytest.raises(RuntimeError, match="Reset"):
        rx.poll()


@pytest.mark.parametrize("cycles,spi", [(5000, False), (2500, True)])
def test_serial_rates(cycles, spi):
    sim, a, b, rx = link(cycles, spi=spi)
    first = [put(a, FIRST, bit=cycles)]
    second = [put(b, SECOND, bit=cycles)]
    assert collect(sim, a, b, rx, cycles * 12) == (first, second)
