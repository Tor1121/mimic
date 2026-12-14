"""Run from the repository root with PYTHONPATH=sw:sw/tests and the pinned decoder."""

import random
from pathlib import Path

import pytest

from mimic.asm import assemble_one
from mimic.sim import Sim
from sigrok import decode
from driver import start


SOURCE = Path(__file__).with_name("seven_segment.pio").read_text()
# Independent transcription of the tutorial's 'Individual Segments Illuminated'.
LIT = ("abcdef", "bc", "abdeg", "abcdg", "bcfg",
       "acdfg", "acdefg", "abc", "abcdefg", "abcfg")
BLANK = 15
PERIOD = 6


def capture(codes, anode=False, source=SOURCE, spi=False, phase=0):
    """Hold each input for one poll. Return every sample, including both blanks."""
    sim = Sim(spi=spi)
    sim.pads_in = BLANK << 11
    start(sim.host, 0, assemble_one(source), common_anode=anode)
    sim.run(20 + phase)
    begin = len(sim.out)
    for code in codes:
        sim.pads_in = code << 11
        sim.run(PERIOD)
    # A real transition closes the final annotation in sigrok.
    sim.pads_in = BLANK << 11
    sim.run(3 * PERIOD)
    assert all(oe & 0xFF == 0xFF for oe in sim.oe[begin:])
    return [v & 0xFF for v in sim.out[begin:]]


def levels(code, anode):
    digit = code & 15
    lit = LIT[digit] if digit < 10 else ""
    mask = sum(1 << i for i, name in enumerate("abcdefg") if name in lit)
    if code & 16:
        mask |= 128
    return mask ^ (255 if anode else 0)


def check_pads(samples, codes, anode):
    off = levels(BLANK, anode)
    first = next(i for i, v in enumerate(samples) if v != off)
    # Two clocks of input synchronisation, 0..5 to the next IN, five to OUT.
    assert 7 <= first <= 12
    expected = [levels(c, anode) for c in codes for _ in range(PERIOD)]
    assert samples == [off] * first + expected + [off] * (len(samples) - first - len(expected))
    return first


def judge(samples, anode):
    polarity = "common-anode" if anode else "common-cathode"
    decoder = "seven_segment:a=0:b=1:c=2:d=3:e=4:f=5:g=6:dp=7:show_unknown=yes"
    return decode(samples, 40_000_000, decoder + ":polarity=" + polarity, channels=8)


def sent(codes):
    return [" "] + [str(c & 15) + ("." if c & 16 else "") for c in codes]


def contents():
    # Literal digit agreement covers 0..8. Test both forms of 9 separately below.
    rng = random.Random(712)
    for _ in range(3):
        yield [d | (rng.randrange(2) << 4) for d in rng.sample(range(9), 9)]


@pytest.mark.parametrize("anode", [False, True])
@pytest.mark.parametrize("codes", list(contents()))
def test_digits(codes, anode):
    samples = capture(codes, anode)
    check_pads(samples, codes, anode)
    got = judge(samples, anode)
    print("anode" if anode else "cathode", got)
    assert got == sent(codes)


@pytest.mark.parametrize("anode", [False, True])
def test_all_inputs_over_spi_setup(anode):
    codes = list(range(32))
    samples = capture(codes, anode, spi=True)
    check_pads(samples, codes, anode)
    got = judge(samples, anode)
    print("all inputs", got)
    # Six invalid codes hold one blank. The table's 9 is labelled q by sigrok.
    expected = sent(range(10)) + sent(range(16, 26)) + [" ."]
    assert len(got) == len(expected)
    assert [(a, b) for a, b in zip(expected, got) if a != b] == [("9", "q"), ("9.", "q.")]


def test_every_input_phase():
    codes = [1, 8, 8, 9, 16, 0, 23]
    assert {check_pads(capture(codes, phase=p), codes, False) for p in range(PERIOD)} == set(range(7, 13))


def test_wrong_program():
    # Two bits short: g and DP go low, turning 8 into 0 on a common cathode.
    codes = [1, 8, 7]
    wrong = SOURCE.replace("out pins, 8", "out pins, 6")
    assert wrong != SOURCE
    assert judge(capture(codes), False) == sent(codes)
    got = judge(capture(codes, source=wrong), False)
    print("wrong program", got)
    assert got != sent(codes)
    assert got == [" ", "1", "0", "7"]
