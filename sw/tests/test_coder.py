"""The line coder (in the model only so far): NRZI and bit stuffing on the
one-bit shifts of an attached machine."""
import random

import pytest

from util import Bench, runs, start

DP, DM = 2, 3            # the pair: D+ on pad 2, D- on pad 3 (bidirectional pads)
COD_EN = 27


def encode(bits, idle=0, stuff=6):
    """Reference: the levels of the first pin, one per bit time, stuff bits included."""
    level, run, out = idle, 0, []
    for b in bits:
        if b == 0:
            level ^= 1
        out.append(level)
        run = run + 1 if b else 0
        if run == stuff:
            level ^= 1
            out.append(level)
            run = 0
    return out


SENDER = """
.program cod_tx
    pull
    mov x, osr
    out null, 32
    set pins, 1             ; coder on
bits:
    out pins, 1
    jmp x-- bits            ; while a stuff bit is due this jumps without counting
    set pins, 0
halt:
    jmp halt
"""


def bench():
    b = Bench()
    b.model.experimental = True
    return b


@pytest.mark.parametrize("seed", range(6))
def test_transmit_is_nrzi_with_stuff_bits_and_the_loop_count_holds(seed):
    rng = random.Random(seed)
    n = rng.choice([40, 64, 77])
    bits = [1 if rng.random() < 0.8 else 0 for _ in range(n)]         # mostly ones: plenty of stuffing
    if seed == 0:
        bits[-7:] = [0, 1, 1, 1, 1, 1, 1]                             # six ones at the very end
    want = encode(bits)
    assert len(want) > n
    b = bench()
    start(b, SENDER, sm=1, set_pins=(COD_EN, 1), out_pins=(DP, 2), out_shift=(True, True, 32),
          fifo_join=("tx",), clkdiv_int_frac=(4,), coder=(), enable=False)
    b.host.put(1, n - 1)
    for i in range(0, n, 32):
        b.host.put(1, sum(bits[i + k] << k for k in range(min(32, n - i))))
    b.host.sm_set_pindirs(1, 3 << DP, 3 << DP)
    begin = len(b.out)
    b.host.set_enabled(1 << 1)
    b.run(8 * (len(want) + 8))
    dp, dm = b.wave(DP)[begin:], b.wave(DM)[begin:]
    first = next(i for i in range(len(dm)) if dm[i])                  # the pair is driven from the first bit on
    got = [dp[first + 8 * k + 4] for k in range(len(want))]
    assert got == want
    assert all(dp[i] != dm[i] for i in range(first, first + 8 * len(want)))
    assert all(nn % 8 == 0 for _, nn in runs(dp[first:first + 8 * len(want)])[:-1])   # every bit two ticks, stuff bits too
    assert b.model.sm[1].pc == 7 and b.model.sm[1].x == 0xFFFFFFFF    # the loop ran out exactly at the end
    assert b.host.tx_empty(1)


RECEIVER = """
.program cod_rx
    set pins, 1             ; coder on: its level is the idle level
    wait 1 pin 0            ; the first bit: D+ rises
.wrap_target
    in pins, 1        [1]   ; three quarters into every bit
.wrap
"""


@pytest.mark.parametrize("off", [-0.01, 0.0, 0.01])
@pytest.mark.parametrize("seed", range(3))
def test_receive_undoes_it_with_a_clock_that_is_off(seed, off):
    rng = random.Random(100 + seed)
    bits = [0] + [1 if rng.random() < 0.8 else 0 for _ in range(127)]  # starts with a 0: an edge
    levels = encode(bits)
    wave = [0] * 40
    t0 = len(wave)
    for k, lv in enumerate(levels):
        while len(wave) < t0 + round((k + 1) * 16 * (1 + off)):
            wave.append(lv)
    wave += [wave[-1]] * 200
    t = {"i": -1}

    def pads():
        t["i"] += 1
        lv = wave[t["i"]] if 0 <= t["i"] < len(wave) else wave[-1]
        return (lv << DP) | ((lv ^ 1) << DM)
    b = Bench(pads=pads)
    b.model.experimental = True
    start(b, RECEIVER, sm=0, set_pins=(COD_EN, 1), in_pins=(DP,), in_shift=(True, True, 32),
          clkdiv_int_frac=(8,), fifo_join=("rx",), edgesync=(), coder=(), enable=False)
    t["i"] = -1
    b.host.set_enabled(1)
    got = []
    for _ in range(len(wave) // 8):
        b.run(8)
        while not b.host.rx_empty(0):
            w = b.host.get(0)
            got += [(w >> k) & 1 for k in range(32)]
    assert got[:128] == bits
