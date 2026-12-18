"""Non-blind second attempt. Reuse the round's PIO, seed, judge and mutant."""
import pytest

from mimic.asm import assemble_one
from mimic.sim import Sim
from verif.heldout.second.seven_segment.driver import start


def capture(first, codes, anode, source, spi=False):
    sim = Sim(spi=spi)
    sim.pads_in = first.BLANK << 11
    start(sim.host, 0, assemble_one(source), anode)
    sim.run(20)
    begin = len(sim.out)
    for code in codes:
        sim.pads_in = code << 11
        sim.run(first.PERIOD)
    sim.pads_in = first.BLANK << 11
    sim.run(3 * first.PERIOD)
    assert all(oe & 255 == 255 for oe in sim.oe[begin:])
    return [v & 255 for v in sim.out[begin:]]


@pytest.mark.parametrize("anode", [False, True])
@pytest.mark.parametrize("index", range(3))
def test_digits(first, index, anode):
    codes = list(first.contents())[index] + [9, 25]
    wave = capture(first, codes, anode, first.SOURCE)
    # The same glyphs except for segment d of both nines.
    blank = first.levels(first.BLANK, anode)
    delay = next(i for i, v in enumerate(wave) if v != blank)
    assert 7 <= delay <= 12
    body = [first.levels(c, anode) ^ (8 if c & 15 == 9 else 0)
            for c in codes for _ in range(first.PERIOD)]
    assert wave == [blank] * delay + body + [blank] * (len(wave) - delay - len(body))
    assert first.judge(wave, anode) == first.sent(codes)


@pytest.mark.parametrize("anode", [False, True])
def test_spi(first, anode):
    samples = capture(first, range(32), anode, first.SOURCE, spi=True)
    assert first.judge(samples, anode) == first.sent(range(10)) + first.sent(range(16, 26)) + [" ."]


def test_wrong_program(first):
    wrong = first.SOURCE.replace("out pins, 8", "out pins, 6")
    codes = [1, 8, 7, 9]
    lines = first.judge(capture(first, codes, False, wrong), False)
    assert lines != first.sent(codes)
    assert lines[:4] == [" ", "1", "0", "7"]
