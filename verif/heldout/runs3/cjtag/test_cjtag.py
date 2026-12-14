"""Run with sw and sw/tests on PYTHONPATH and the pinned sigrok decoders."""
from pathlib import Path
import random

import pytest

from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

from driver import Probe, ScriptedTarget


SOURCE = Path(__file__).with_name("cjtag.pio").read_text()
RNG = random.Random(11497)
CASES = [(RNG.getrandbits(4), RNG.getrandbits(32),
          RNG.getrandbits(2) << 2 | 1, RNG.getrandbits(32)) for _ in range(3)]


def bits(value, width):
    return [(value >> i) & 1 for i in range(width)]


def transaction(case):
    """Expected TAP walk and target script, including clocks outside Shift."""
    ir, dr, ir_out, dr_out = case
    tms = ([1] * 5 + [0] +                            # reset then idle
           [1, 1, 0, 0] + [0] * 3 + [1, 1, 0] +      # IR, exit on last bit
           [1, 0, 0] + [0] * 31 + [1, 1, 0] +        # DR, likewise
           [0] * 11)                                  # finish a target RX word

    def data(instr, value):
        return [0] * 10 + bits(instr, 4) + [0] * 5 + bits(value, 32) + [0] * 13

    return list(zip(tms, data(ir, dr))), data(ir_out, dr_out)


def exchange(case, source=SOURCE, spi=False):
    # Wire probe pad 1 to target pad 2, with a keeper initially high.
    # GPIO 0 (TCKC) reads back at both machines. No external data source.
    held = 1

    def pads():
        nonlocal held
        out, oe = sim.model.pads_out, sim.model.pads_oe
        assert oe & 6 != 6, "both ends driving TMSC"
        if oe & 6:
            held = int(bool(out & oe & 6))
        return (out & 1) | (held * 6)

    sim = Sim(pads=pads, spi=spi)
    programs = assemble(source)
    ir, dr, ir_out, dr_out = case
    _, script = transaction(case)
    target = ScriptedTarget(sim.host, programs["cjtag_target"], script)
    probe = Probe(sim.host, programs["cjtag"])
    probe.reset()
    assert probe.shift_ir(ir, 4) == ir_out
    assert probe.shift_dr(dr, 32) == dr_out
    assert probe.clock([(0, 0)] * 11) == [0] * 11
    received = target.received()
    sim.run(20)
    # Each input sample resolves the pad latches and OE of the preceding tick.
    return [v & 3 for v in sim.inp[1:]], sim.oe[:-1], received


def check_wire(case, capture, selection=7):
    wave, oe, received = capture
    pairs, script = transaction(case)
    assert received == pairs
    rises = [i for i in range(1, len(wave)) if wave[i] & 1 and not wave[i-1] & 1]
    falls = [i for i in range(1, len(wave)) if wave[i-1] & 1 and not wave[i] & 1]
    assert len(rises) == len(falls) + 1 == 38 + 3 * len(pairs)
    toggles = [sum(wave[t] != wave[t-1] for t in range(r+1, f))
               for r, f in zip(rises, falls + [len(wave)])]
    assert toggles == [10] + [0] * 24 + [selection] + [0] * (len(rises) - 26)
    assert all(e & 3 == 3 for e in oe[rises[0]:falls[37]])
    levels = [wave[r] >> 1 for r in rises]
    assert levels[:38] == [1] * 25 + [0] + [0, 0, 1, 1, 0, 0, 0, 1, 0, 0, 0, 0]
    assert all(r - f == 5 for f, r in zip(falls, rises[1:]))
    for k, ((tms, tdi), tdo) in enumerate(zip(pairs, script)):
        i = 38 + 3 * k
        a, b, c = rises[i:i+3]
        assert levels[i:i+3] == [1 ^ tdi, tms, tdo]
        assert b - a == c - b == 10
        if k not in (0, 6, 16, 53):  # gaps allowed between driver calls
            assert a - rises[i-1] == 10
        assert all(e == 3 for e in oe[a-3:b+5])  # probe through TMS
        assert oe[c-5:c] == [5] * 5             # target only for TDO low phase
        assert oe[c:c+5] == [1] * 5             # keeper through high phase
    return falls[25]  # first falling edge after selection


def judge(wave):
    lines = decode(wave, 40_000_000, "cjtag:tckc=0:tmsc=1",
                   "cjtag=cjtag_oac:cjtag_ec:cjtag_cp:oscan1:bitstring-tdi:bitstring-tdo",
                   channels=2)
    assert lines[:12] == ["CJTAG_OAC"] * 4 + ["CJTAG_EC"] * 4 + ["CJTAG_CP"] * 4
    assert lines.count("OSCAN1") == 64
    return [line for line in lines[12:] if line != "OSCAN1"]


def expected(case):
    ir, dr, ir_out, dr_out = case
    return [f"{reg} {pin}: {value:0{width}b} (0x{value:x}), {width} bits"
            for reg, width, tx, rx in (("IR", 4, ir, ir_out), ("DR", 32, dr, dr_out))
            for pin, value in (("TDI", tx), ("TDO", rx))]


# The pinned judge remains in FOUR_WIRE with the specified seven changes.
# This test-only variant omits the last toggle but keeps its duration. Never
# ship it as a connect sequence. Check the entire remaining capture for
# equality before using its decoder results for the OScan1 part.
SIX = SOURCE.replace("set pins, 1              [2]", "nop [2]")


@pytest.mark.parametrize("case", CASES)
def test_oscan1(case):
    actual = exchange(case)
    start = check_wire(case, actual)
    diagnostic = exchange(case, SIX)
    assert check_wire(case, diagnostic, selection=6) == start
    assert diagnostic[0][start:] == actual[0][start:]
    assert diagnostic[1] == actual[1]
    lines = judge(diagnostic[0])
    print(*lines, sep="\n")
    assert lines == expected(case)


@pytest.mark.parametrize("case", CASES)
def test_seven_toggle_sigrok(case):
    wave, _, _ = exchange(case)
    try:
        lines = judge(wave)
    except AssertionError as error:
        if "invalid literal for int() with base 2: '0b0NoneNone'" in str(error):
            pytest.xfail("pinned decoder stays in FOUR_WIRE after seven changes")
        raise
    assert lines == expected(case)


def test_missing_inversion():
    # Remove nTDI inversion in the PIO, preserving timing and all TMS bits.
    case = CASES[0]
    broken = exchange(case, SOURCE.replace("mov pins, !y", "mov pins, y"))
    pairs, _ = transaction(case)
    assert broken[2] == [(tms, tdi ^ 1) for tms, tdi in pairs]
    bad = exchange(case, SIX.replace("mov pins, !y", "mov pins, y"))
    lines = judge(bad[0])
    ir, dr, ir_out, dr_out = case
    assert lines != expected(case)
    assert lines == expected((ir ^ 15, dr ^ 0xffffffff, ir_out, dr_out))


def test_spi():
    check_wire(CASES[0], exchange(CASES[0], spi=True))


def test_store_boundary():
    # The probe alone with TDO tied high during the released slots.
    # A full 512-word burst and one more packet, with no word-boundary gaps.
    sim = Sim()
    sim.pads_in = 2
    probe = Probe(sim.host, assemble(SOURCE)["cjtag"])
    assert probe.clock([(0, 0)] * 3073) == [1] * 3073
    tck = sim.line(0)
    rises = [i for i in range(1, len(tck)) if tck[i] and not tck[i-1]][38:]
    assert len(rises) == 3 * 3073
    assert rises[:-3] == list(range(rises[0], rises[0] + 3072 * 30, 10))
    assert rises[-3] - rises[-4] > 10
    assert rises[-1] - rises[-3] == 20
