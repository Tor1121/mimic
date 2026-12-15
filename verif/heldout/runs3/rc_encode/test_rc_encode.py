"""Run with pytest from the repository root with the pinned SIGROKDECODE_DIR."""
from itertools import groupby
from pathlib import Path
import random
import sys

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(HERE), str(SW), str(SW / "tests")]

from driver import RcEncode, pack
from mimic.asm import assemble_one
from mimic.sim import Sim
from sigrok import decode

SOURCE = (HERE / "rc_encode.pio").read_text()
DOUT, TE = 12, 2
OSC = 50_000
FRAME = 4 * (12 * 8 + 32)  # ticks of four oscillator periods


def contents():
    rng = random.Random(2262)
    return [("".join(rng.choice("01f") for _ in range(12 - n)),
             "".join(rng.choice("01") for _ in range(n))) for n in (0, 4, 6)]


def check_timing(wave, codes, clock):
    """Check every run against the figures on pp. 4-6, including word boundaries."""
    widths = {"0": [4, 12, 4, 12], "1": [12, 4, 12, 4], "f": [4, 12, 12, 4]}
    expected = []
    for address, data in codes:
        word = [n for symbol in address + data for n in widths[symbol]] + [4, 124]
        expected.extend(word * 4)
    assert clock % OSC == 0
    expected = [n * (clock // OSC) for n in expected]
    runs = [sum(1 for _ in group) for _, group in groupby(wave)]
    assert wave[0] == wave[-1] == 0
    assert runs[1:-1] == expected[:-1]
    assert runs[-1] >= expected[-1]  # final sync low runs into idle


def judge(wave, clock):
    return decode(wave, clock, "rc_encode:data=0", "rc_encode=bits", channels=1)


def annotations(codes):
    return [bit for address, data in codes for _ in range(4)
            for bit in [*address, *data, "Sync"]]


def transmit(source, codes, clock):
    sim = Sim(spi=True)
    tx = RcEncode(sim.host, 0, assemble_one(source), DOUT, clock, OSC)
    for address, data in codes:
        tx.send(address, data)
    sim.run((len(codes) * FRAME + 16) * (4 * clock // OSC))
    return sim.wave(DOUT)


@pytest.mark.parametrize("clock", [40_000_000, 100_000])
def test_three_frames(clock):
    codes = contents()
    wave = transmit(SOURCE, codes, clock)
    got = judge(wave, clock)
    assert got == annotations(codes)
    check_timing(wave, codes, clock)


def test_wrong_program():
    # Consume the same bits without driving them. Every high lasts 12 periods.
    broken = SOURCE.replace("out pins, 1", "out null, 1")
    assert broken != SOURCE
    codes = contents()
    clock = 100_000  # same oscillator and wire timing, fewer model clocks
    got = judge(transmit(broken, codes, clock), clock)
    assert got == (["1"] * 12 + ["Sync"]) * (4 * len(codes))
    assert got != annotations(codes)


def test_transmit_enable():
    clock = 100_000
    tick = 4 * clock // OSC
    code = contents()[1]
    sim = Sim()
    sim.pads_in = 1 << TE
    tx = RcEncode(sim.host, 0, assemble_one(SOURCE), DOUT, clock, OSC)
    tx.arm(TE, *code)
    sim.run(64 * tick)
    assert not any(sim.wave(DOUT))
    # Release /TE during the second frame. Both frames must finish.
    sim.pads_in = 0
    sim.run((FRAME + 64) * tick)
    sim.pads_in = 1 << TE
    sim.run(FRAME * tick)
    check_timing(sim.wave(DOUT), [code, code], clock)
    # A short press must start a whole new frame without another host write.
    start = len(sim.out)
    sim.pads_in = 0
    sim.run(8 * tick)
    sim.pads_in = 1 << TE
    sim.run(FRAME * tick)
    check_timing(sim.wave(DOUT)[start:], [code], clock)


@pytest.mark.parametrize("address,data", [("0" * 11, ""), ("1" * 5, "0" * 7),
                                          ("f" * 11, "f"), ("x" * 12, "")])
def test_invalid_pins(address, data):
    with pytest.raises(ValueError):
        pack(address, data)
