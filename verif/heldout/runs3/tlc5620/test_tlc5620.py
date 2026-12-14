"""Run with pytest and SIGROKDECODE_DIR pointing to the pinned decoders."""
import random
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "sw"), str(ROOT / "sw/tests")]

from mimic.asm import assemble_one
from mimic.sim import Sim
from sigrok import decode, pack
from verif.heldout.runs3.tlc5620.driver import Tlc5620

SOURCE = (HERE / "tlc5620.pio").read_text()
DECODER = ("tlc5620:data=0:clk=1:load=2:ldac=3"
           ":vref_a=1.5:vref_b=1.5:vref_c=1.5:vref_d=1.5")
ROWS = "tlc5620=fields:registers:voltage-updates:events:errors"


def contents():
    """Three sets of four DACs, each written in a shuffled order."""
    rng = random.Random(5620)
    return [(ch, rng.randrange(256), rng.choice((1, 2)))
            for _ in range(3) for ch in rng.sample(range(4), 4)]


def capture(sent, buffered, padded, source=SOURCE, spi=False):
    sim = Sim(spi=spi)
    dac = Tlc5620(sim.host, 0, assemble_one(source), buffered=buffered, padded=padded)
    start = len(sim.out)
    for n, command in enumerate(sent, 1):
        dac.write(*command, commit=buffered and n % 4 == 0)
    sim.run(700 * len(sent))  # even a padded write with LDAC takes <700 clocks
    assert all(oe & 15 == 15 for oe in sim.oe[start:])
    return [sim.line(p)[start:] for p in range(4)]


def judge(waves):
    return decode(pack(*waves), 40_000_000, DECODER, ROWS, channels=4)


def expected(sent, buffered):
    lines = []
    volts = {}
    for n, (ch, code, gain) in enumerate(sent, 1):
        name = "DAC" + "ABCD"[ch]
        volts[name] = f"{1.5 * code * gain / 256:.2f}V"  # SLAS081E p. 3
        dest = "register value" if buffered else "voltage"
        lines += [f"DAC select: {name}", f"Gain: x{gain}", f"DAC value: {code}",
                  "Falling edge on LOAD", f"Setting {name} {dest} to {volts[name]}"]
        if buffered and n % 4 == 0:
            values = " ".join(f"{key}={volts[key]}" for key in sorted(volts))
            lines += ["Falling edge on LDAC", "Updating voltages: " + values]
    return lines


def edges(wave):
    return [i for i in range(1, len(wave)) if wave[i] != wave[i - 1]]


def check_pads(waves, sent, buffered, padded, spi=False):
    """Check edge times in 25 ns samples, including clocks sigrok may discard."""
    data, clk, load, ldac = waves
    assert (clk[0], load[0], ldac[0]) == (0, 1, buffered)
    width = 16 if padded else 11
    clocks = edges(clk)
    assert len(clocks) == 2 * width * len(sent)
    loads, updates = [], []
    ready = 0
    for n, (ch, code, gain) in enumerate(sent):
        start = clocks[2 * width * n]
        assert start >= ready
        if n and not spi:
            assert start == ready  # continuously fed by the direct bus
        bits = ("00000" if padded else "") + f"{ch:02b}{gain - 1}{code:08b}"
        for k, bit in enumerate(bits):
            rise = start + 40 * k
            i = 2 * (width * n + k)
            assert clocks[i:i + 2] == [rise, rise + 20]
            assert data[rise:rise + 40] == [int(bit)] * 40
        latch = start + 40 * width
        loads += [latch, latch + 15]
        ready = latch + 30  # LOAD low, branch, PULL, OUT X
        if buffered and n % 4 == 3:
            updates += [latch + 20, latch + 35]
            ready += 20  # two SETs including the low pulse
    assert edges(load) == loads
    assert edges(ldac) == updates


@pytest.mark.parametrize("buffered", [False, True])
@pytest.mark.parametrize("padded", [False, True])
def test_three_groups(buffered, padded):
    sent = contents()
    waves = capture(sent, buffered, padded)
    check_pads(waves, sent, buffered, padded)
    assert judge(waves) == expected(sent, buffered)


def test_spi_host():
    # A status read plus a write at 5 MHz leaves gaps between commands.
    sent = [(0, 0, 1), (1, 255, 2), (2, 0x55, 2), (3, 0xAA, 1)]
    waves = capture(sent, True, False, spi=True)
    check_pads(waves, sent, True, False, spi=True)
    assert judge(waves) == expected(sent, True)


def test_wrong_program():
    # Discard each outgoing bit. Keep the clock, LOAD and LDAC intact.
    broken = SOURCE.replace("out pins, 1", "out null, 1")
    assert broken != SOURCE
    sent = contents()
    got = judge(capture(sent, False, False, source=broken))
    assert got != expected(sent, False)
    # Demand a real decode of every bad command, not a failed decoder.
    assert got == expected([(0, 0, 1)] * len(sent), False)
