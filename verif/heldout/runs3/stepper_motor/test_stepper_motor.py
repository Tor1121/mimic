"""Set SIGROKDECODE_DIR to the pinned decoders and run pytest on this file."""
from pathlib import Path
import random
import sys

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "sw"), str(ROOT / "sw/tests")]

from mimic.asm import assemble_one
from mimic.sim import Sim
from sigrok import decode, pack
from verif.heldout.runs3.stepper_motor.driver import Stepper, encode

SOURCE = (HERE / "stepper_motor.pio").read_text()
CLOCK = 40_000_000


def contents():
    rng = random.Random(8825)
    for _ in range(3):
        divisions = [1, 2, 4, 8, 16, 32]
        rng.shuffle(divisions)
        moves = [(rng.choice([-1, 1]) * rng.randint(1, 5), d, rng.randint(16, 48))
                 for d in divisions]
        # A real final move in the opposite direction closes the last
        # measured interval. Sigrok needs two rises to mark an interval.
        moves.append((-1 if moves[-1][0] > 0 else 1, 32, 16))
        yield moves


def run(moves, source=SOURCE, spi=False):
    sim = Sim(spi=spi)
    motor = Stepper(sim.host, 0, assemble_one(source))
    motor.start(moves)
    sim.run(sum(abs(n) * period * 10 for n, _, period in moves) + 400)
    assert motor.idle()
    return sim


def annotations(sim):
    return decode(pack(sim.line(0), sim.line(1)), CLOCK,
                  "stepper_motor:step=0:dir=1", channels=2)


def expected(moves):
    """Signed position in input pulses, independent of the MODE pins."""
    position = 0
    lines = []
    for count, _, period in moves:
        for _ in range(abs(count)):
            position += 1 if count > 0 else -1
            lines.extend([f"{4_000_000 / period:.0f} steps/s", f"{position} steps"])
    return lines[:-2]  # no following edge for the final pulse


def check_pads(sim, moves):
    """SLVSA73F Fig. 1 and Table 1, one sample every 25 ns."""
    step = sim.line(0)
    controls = pack(*(sim.line(p) for p in range(1, 5)))
    rises = [i for i in range(1, len(step)) if step[i] and not step[i - 1]]
    falls = [i for i in range(1, len(step)) if not step[i] and step[i - 1]]
    pulses = [(n > 0, division, period) for n, division, period in moves
              for _ in range(abs(n))]
    assert not step[0] and not step[-1]
    assert len(rises) == len(falls) == len(pulses)
    assert rises[0] >= 76 and len(step) - falls[-1] >= 76
    assert all(oe & 31 == 31 for oe in sim.oe[rises[0] - 76:])
    for i, (forward, division, period) in enumerate(pulses):
        r, f = rises[i], falls[i]
        assert f - r >= 76, "STEP high shorter than 1.9 us"
        assert f - r == 80
        if i + 1 < len(rises):
            assert rises[i + 1] - f >= 76
            assert rises[i + 1] - r == period * 10 >= 160
        cmd = controls[r]
        assert controls[r - 26:r + 26] == [cmd] * 52
        assert cmd & 1 == forward
        assert (1, 2, 4, 8, 16, 32, 32, 32)[cmd >> 1] == division


@pytest.mark.parametrize("moves", contents())
def test_seeded(moves):
    sim = run(moves, spi=True)
    lines = annotations(sim)
    print(moves, lines)
    assert lines == expected(moves)
    check_pads(sim, moves)


def test_maximum_rate():
    # More commands than fit in a FIFO, with a reversal on every edge.
    moves = [((-1) ** i, 1 << (i % 6), 16) for i in range(24)]
    sim = run(moves, spi=True)
    assert annotations(sim) == expected(moves)
    check_pads(sim, moves)


def test_controls_discarded():
    moves = [(3, 1, 16), (-2, 1, 20)]
    broken = SOURCE.replace("out pins, 4", "out null, 4")
    lines = annotations(run(moves, broken))
    # Same pulse train but DIR stuck low. Require a real, wrong decode.
    print("discarded controls", lines)
    assert lines == expected([(-3, 1, 16), (-2, 1, 20)])
    assert lines != expected(moves)


def test_short_high():
    # Move a tick from high to low. Rising edges (and sigrok) are unchanged.
    moves = [(2, 16, 16), (-2, 32, 24)]
    broken = SOURCE.replace("side 1 [7]", "side 1 [6]\n    nop side 0")
    sim = run(moves, broken)
    assert annotations(sim) == expected(moves)
    with pytest.raises(AssertionError, match="STEP high shorter"):
        check_pads(sim, moves)


def test_busy_and_restart():
    sim = Sim()
    motor = Stepper(sim.host, 1, assemble_one(SOURCE))
    motor.start([(3, 4, 16)])
    sim.run(300)
    # Even with the stream finished and the FIFO empty, X still counts.
    with pytest.raises(RuntimeError):
        motor.start([(-1, 2, 16)])
    sim.run(500)
    assert motor.idle()
    sim.run(800)  # leave the machine waiting for the next batch
    motor.start([(-1, 2, 16)])
    sim.run(400)
    assert motor.idle()
    step = sim.line(0)
    rises = [i for i in range(1, len(step)) if step[i] and not step[i - 1]]
    assert [sim.line(1)[i] for i in rises] == [1, 1, 1, 0]
    assert rises[-1] - rises[-2] > 800
    assert sum(step) == 4 * 80


def test_encoding_limits():
    assert encode([(4096, 32, 65551)]) == [0xfffb, 0xffff]
    assert len(encode([(-1, 1, 16)] * 511)) == 1022
    for move in [(0, 1, 16), (-4097, 1, 16), (1, 3, 16), (1, 1, 15), (1, 1, 65552)]:
        with pytest.raises(ValueError):
            encode([move])
    with pytest.raises(ValueError):
        encode([(1, 1, 16)] * 512)
