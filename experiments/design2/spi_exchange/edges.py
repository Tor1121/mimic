"""Controller timing, the two earlier programs and the overflow bit."""
from pathlib import Path
import random

import pytest

from burst import configuration
from check_burst import expect, setup
from mimic.asm import assemble
from test_spi_target import MISO, MOSI, SCK


def version(port, previous):
    if previous:
        code = Path(__file__).parent / "history" / (previous + ".pio")
        port.prog = assemble(code.read_text())["spi_burst"]
        cfg = configuration(port.prog, MOSI, MISO)
        if previous == "manual":
            cfg.set_out_shift(False, False, 32).set_mov_status(True, 4)
        port.cfg = cfg


@pytest.mark.parametrize("old,half,minimum", [("manual", 8, -2), ("manual", 9, 0),
                                              ("manual", 10, 2), ("refill", 8, 3),
                                              (None, 8, 3)])
def test_33rd_bit(old, half, minimum):
    b, c, port = setup(half)
    version(port, old)
    points = []
    for pause in range(36):
        port.arm(bytes(4) + b"\x80")
        b.run(10)
        c.select()
        assert c.bits(0, n=31) == 0
        assert c.bits(0, n=1, pause_low=pause) == 0
        first = len(b.out)
        b.run(half)
        c._set(SCK, 1)
        b.run(half)
        # How many clocks before the rising edge was bit 33 on MISO?
        delta = half - next(k for k, value in enumerate(b.out[first:]) if value & (1 << MISO))
        points.append((delta, pause))
        c._set(SCK, 0)
        c.select(False)
        assert port.poll() == (bytes(4), 1, 0)
    print("Minimum lead", old, half, min(points))
    assert min(points)[0] == minimum


@pytest.mark.parametrize("old,half", [("refill", 7), ("refill", 8), (None, 7), (None, 8)])
def test_extra_bit(old, half):
    b, c, port = setup(half)
    version(port, old)
    missed = []
    for pause in range(38):
        port.arm()
        b.run(10)
        c.select()
        c.bits(0, n=160)
        c.bits(0, n=1, pause_low=pause)
        c.select(False, wait=40)
        try:
            result = port.poll()
        except BufferError:
            continue
        assert result == (bytes(20), 0, 0)
        missed.append(pause)
    assert missed == ([13, 37] if old == "refill" and half == 7 else [])


def test_minimum_period_all_lengths():
    s = random.Random(9113)
    b, c, port = setup(8)
    for n in range(161):
        data, reply = s.randbytes(20), s.randbytes(20)
        port.arm(reply)
        b.run(4)
        c.select(wait=12)
        before = len(c.miso_driven)
        got = c.bits(int.from_bytes(data, "big") >> (160 - n), n=n)
        assert all(c.miso_driven[before:])
        c.select(False, wait=32)
        assert got == int.from_bytes(reply, "big") >> (160 - n)
        assert c.miso() is None
        assert port.poll() == expect(data, n)


def test_stop_inside_a_word_and_start_again():
    s = random.Random(411)
    b, c, port = setup(8)
    for n in (7, 8, 9, 31, 32, 33, 127, 128, 129, 159, 160):
        data, reply = s.randbytes(20), s.randbytes(20)
        port.arm(reply)
        c.select(wait=12)
        for k in range(n):
            outgoing = (data[k // 8] >> (7 - k % 8)) & 1
            incoming = (reply[k // 8] >> (7 - k % 8)) & 1
            low, high = s.randrange(53), s.randrange(53)
            assert c.bits(outgoing, n=1, pause_low=low, pause_high=high) == incoming
        c.select(False, wait=32)
        assert c.miso() is None
        assert port.poll() == expect(data, n)
