"""Non-blind second attempt. The original two-word format is tested separately."""
from pathlib import Path

import pytest

from mimic.asm import assemble_one
from mimic.sim import Sim
from sigrok import decode, pack
from verif.heldout.second.caliper.driver import send

SOURCE = Path(__file__).with_name("caliper.pio").read_text()


def capture(pair, inches, source=SOURCE):
    sim = Sim(spi=True)
    send(sim.host, assemble_one(source), pair, inches)
    sim.run(26000)
    return pack(sim.line(0), sim.line(1))


@pytest.mark.parametrize("index", range(3))
@pytest.mark.parametrize("inches", [False, True])
def test_positions(first, index, inches):
    pair = first.PAIRS[index]
    wave = capture(pair, inches)
    rises = first.edges(wave, 1)
    assert len(rises) == len(first.edges(wave, 0)) == 48
    for offset, counts in zip((0, 24), pair):
        edges = rises[offset:offset + 24]
        assert all(444 <= b - a <= 445 for a, b in zip(edges, edges[1:]))
        value = sum((wave[t] >> 1) << k for k, t in enumerate(edges))
        assert value & 0xffff == round(abs(counts) / 20480 * (2000 if inches else 2540))
        assert value >> 16 == (128 if inches else 0) + (16 if counts < 0 else 0)
    lines = decode(wave, first.HZ, first.JUDGE, channels=2)
    print(pair, lines)
    assert first.agrees(lines, pair)
    assert all(s.endswith("in" if inches else "mm") for s in lines)


def test_broken_program(first):
    wrong = SOURCE.replace("out pins, 1", "out pins, 2")
    pair = first.PAIRS[0]
    wave = capture(pair, False, wrong)
    assert len(first.edges(wave, 1)) == 24
    assert not first.agrees(decode(wave, first.HZ, first.JUDGE, channels=2), pair)


@pytest.mark.parametrize("index", range(3))
def test_translate_scale(first, index):
    """Receive the actual scale format on 2/3 and send converted words on 0/1."""
    pair = first.PAIRS[index]
    raw = first.capture(pair)
    first.check_frame(raw, pair)
    assert not first.agrees(decode(raw, first.HZ, first.JUDGE, channels=2), pair)

    sim = Sim()
    reader = first.Readout(sim.host, 1, first.PROGRAMS["caliper_rx"], 2)
    sim.run(7000)
    for sample in raw:
        sim.pads_in = ((sample & 1) << 3) | ((sample >> 1) << 2)
        sim.run(1)
    measured = reader.read()
    assert measured == pair
    send(sim.host, assemble_one(SOURCE), measured)
    sim.run(26000)
    wave = pack(sim.line(0), sim.line(1))
    assert first.agrees(decode(wave, first.HZ, first.JUDGE, channels=2), pair)
