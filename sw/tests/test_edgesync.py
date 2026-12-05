"""EDGESYNC (in the model only so far): a clock divider that restarts on the
edges of the line, so a receive loop of two instructions stays in step with
a transmitter whose clock is not the chip's."""
import random

import pytest

from util import Bench, start

RX = 3
# Two ticks a bit. The first falling edge starts it; from then on IN samples
# the bits one after the other.
RECEIVER = """
.program nrz_rx
    wait 0 pin 0      [1]   ; the start bit (low), and on into the first data bit
.wrap_target
    in pins, 1        [1]
.wrap
"""


def stream(n, seed, longest_run=6):
    """Random bits with no run longer than `longest_run`, as a stuffed line has."""
    rng = random.Random(seed)
    bits = []
    while len(bits) < n:
        b = rng.getrandbits(1)
        if len(bits) >= longest_run and len(set(bits[-longest_run:])) == 1:
            b = 1 - bits[-1]
        bits.append(b)
    return bits


def line(bits, clocks_per_bit, lead=40):
    """Idle high, one low start bit, the bits, idle; sampled once a clock."""
    wave = [1] * lead
    t0 = len(wave)
    for k, b in enumerate([0] + bits):
        while len(wave) < t0 + round((k + 1) * clocks_per_bit):
            wave.append(b)
    return wave + [1] * 40


def receive(bits, clocks_per_bit, edgesync, div=8):
    wave = line(bits, clocks_per_bit)
    t = {"i": -1}

    def pads():
        t["i"] += 1
        return (wave[t["i"]] if 0 <= t["i"] < len(wave) else 1) << RX
    b = Bench(pads=pads)
    b.model.edgesync_on = True
    start(b, RECEIVER, sm=0, in_pins=(RX,), in_shift=(True, True, 32), clkdiv_int_frac=(div,),
          fifo_join=("rx",), edgesync=(edgesync,), enable=False)
    t["i"] = -1                     # the line starts when the machine does
    b.host.set_enabled(1)
    got = []
    for _ in range(len(wave) // 8 + 4):
        b.run(8)
        while not b.host.rx_empty(0):
            w = b.host.get(0)
            got += [(w >> k) & 1 for k in range(32)]
    return got


# Measured with this bench (three streams of 416 bits, runs of up to six equal
# bits): at 16 clocks a bit it holds from 4% fast to 3% slow, at 8 clocks a
# bit from 4% fast to 2% slow. One clock of the asymmetry is the rule itself:
# an edge on the same clock as a tick lets that tick happen.
@pytest.mark.parametrize("off", [-0.03, -0.015, -0.0025, 0.0, 0.0025, 0.015, 0.025])
@pytest.mark.parametrize("seed", [5, 6])
def test_a_two_instruction_loop_follows_a_transmitter_with_another_clock(off, seed):
    bits = stream(416, seed)
    assert receive(bits, 16 * (1 + off), edgesync=True)[:len(bits)] == bits


@pytest.mark.parametrize("off", [-0.03, 0.0, 0.015])
def test_at_eight_clocks_a_bit(off):
    bits = stream(416, seed=7)
    assert receive(bits, 8 * (1 + off), edgesync=True, div=4)[:len(bits)] == bits


def test_without_it_the_same_loop_loses_the_line():
    bits = stream(416, seed=5)
    assert receive(bits, 16.0, edgesync=False)[:len(bits)] == bits         # equal clocks: fine
    wrong = receive(bits, 16 * 1.01, edgesync=False)[:len(bits)]
    first = next(i for i, (a, b) in enumerate(zip(wrong, bits)) if a != b)
    assert first < 100                                                     # 1% off: lost within a hundred bits
