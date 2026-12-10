"""LPC host (`lpc.pio`) on the reference model, judged by sigrok's `lpc` decoder.

Run from the `sw` directory of the repository, with the judge's decoders:

    export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge
    cd sw && python3 -m pytest -q ../verif/heldout/runs/lpc/test_lpc.py

The bench: `mimic.sim.Sim` runs the program; an LPC peripheral written from
the specification (`lpc_peer.py`) is on the wires and answers; the six
wires (LFRAME#, LCLK, LAD[3:0]), one sample per chip clock, go to
sigrok-cli.

What the judge can confirm, found by running it (REPORT.md has the
details): read cycles without wait states, in full. Of a write it reports
the cycle type and the address, and then reads the rest in the order of a
read (TAR, SYNC, DATA, TAR), which is not the order the specification gives
a write (DATA, TAR, SYNC, TAR). Wait states it takes for data, and on an
abort it stops with an exception. So writes, wait states, the error SYNC
and the abort are checked here against the bench peripheral, and against
the judge as far as it goes.
"""
import os
import random
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.join(HERE, "..", "..", "..", "..", "sw")
sys.path[:0] = [p for p in (SW, os.path.join(SW, "tests"), HERE) if p not in sys.path]

import sigrok                                    # noqa: E402
from sigrok import decode, pack                  # noqa: E402
from mimic.asm import assemble                   # noqa: E402
from mimic.sim import Sim                        # noqa: E402

from driver import LpcError, LpcHost             # noqa: E402
from lpc_peer import Peripheral                  # noqa: E402

LAD, CLK, FRAME = 0, 4, 5
CLK_HZ = 40_000_000                              # the chip's clock: one sample a clock
SEED = 20261210
SOURCE = open(os.path.join(HERE, "lpc.pio")).read()

needs_judge = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")


def program(source=SOURCE):
    return assemble(source)["lpc_host"]


def bench(prog=None, **peripheral):
    per = Peripheral(lad=LAD, clk=CLK, **peripheral)
    sim = Sim(pads=per.pads)
    per.sim = sim
    lpc = LpcHost(sim.host, 0, prog or program(), lad=LAD, clk=CLK)
    sim.run(16)                                  # some idle clocks before the first cycle
    return sim, per, lpc


def wires(sim):
    """The six wires as sigrok channels 0..5: LFRAME#, LCLK, LAD[0..3]."""
    return pack(sim.line(FRAME), sim.line(CLK), *[sim.line(LAD + b) for b in range(4)])


def judge(sim):
    """Every line sigrok's decoder prints for the recording, all annotation
    classes, warnings included."""
    sim.run(16)
    return decode(wires(sim), CLK_HZ, "lpc:lframe=0:lclk=1:lad0=2:lad1=3:lad2=4:lad3=5", channels=6)


def cycles_of(lines):
    """The judge's lines, one list per cycle."""
    out = []
    for line in lines:
        if line == "Start of cycle for a target":
            out.append([])
        assert out, "the decoder printed %r before any START" % line
        out[-1].append(line)
    return out


def read_lines(kind, addr, data):
    """What the decoder prints for a read cycle that is right in every field."""
    return ["Start of cycle for a target",
            "Cycle type: %s read" % ("I/O" if kind == "io" else "Memory"),
            "Address: 0x%0*x" % (4 if kind == "io" else 8, addr),
            "TAR, cycle 0: 1111",                # the host's turn-around: 1111, then released (pulled up)
            "TAR, cycle 1: 1111",
            "SYNC, cycle 0: 0000",
            "DATA: 0x%02x" % data,
            "TAR, cycle 0: 1111",                # the peripheral's turn-around
            "TAR, cycle 1: 1111"]


def contents():
    """Three contents from one seed: each a list of (kind, address, byte)."""
    rng = random.Random(SEED)
    out = []
    for _ in range(3):
        c = []
        for _ in range(12):
            kind = rng.choice(["io", "mem"])
            c.append((kind, rng.randrange(1 << (16 if kind == "io" else 32)), rng.randrange(256)))
        out.append(c)
    return out


def run_reads(content, prog=None):
    sim, per, lpc = bench(prog)
    lpc.timeout = 2000                           # clocks to wait for an answer (a cycle is some 40)
    for kind, addr, data in content:
        (per.io if kind == "io" else per.mem)[addr] = data
    got = []
    for kind, addr, _ in content:
        try:
            got.append(lpc.io_read(addr) if kind == "io" else lpc.mem_read(addr))
        except (LpcError, TimeoutError) as e:    # (only programs made wrong get here)
            got.append(str(e))
    return sim, per, got


# ---- the claim: reads, as the judge sees them -----------------------------------------
@needs_judge
@pytest.mark.parametrize("n", range(3))
def test_reads_are_what_sigrok_reports(n):
    content = contents()[n]
    sim, per, got = run_reads(content)
    assert got == [d for _, _, d in content]                       # the chip's host got the bytes
    assert per.log == [(k + "_read", a, d) for k, a, d in content]  # the peripheral saw these cycles
    assert per.contention == 0 and per.aborts == 0
    lines = judge(sim)
    assert lines == [x for k, a, d in content for x in read_lines(k, a, d)]
    assert not [x for x in lines if "expected" in x or "reserved" in x or "Warning" in x]


def test_clock_and_frame_shape():
    """LCLK is a half of the chip's clock and never stops; the one long
    period is the START clock. LFRAME# is low across exactly one rising
    edge, from a tick before it to a tick after it."""
    sim, per, lpc = bench()
    per.io[0x1234] = 0x5A
    lpc.request([0, 1, 2, 3, 4])                 # two I/O reads queued at once: back to back
    lpc.request([0, 1, 2, 3, 4])
    assert lpc.answer() == (0, 0x5A) and lpc.answer() == (0, 0x5A)
    sim.run(8)
    clk, frame = sim.line(CLK), sim.line(FRAME)
    first = clk.index(0)                         # the machine has started
    runs, k = [], first
    while k < len(clk):
        j = k
        while j < len(clk) and clk[j] == clk[k]:
            j += 1
        runs.append((clk[k], j - k))
        k = j
    runs = runs[:-1]
    assert all(n == 1 for v, n in runs if v == 0)                 # low: always one tick
    assert sorted(n for v, n in runs if v == 1 and n != 1) == [2, 2]   # high: one tick, but for two STARTs
    rising = [i for i in range(1, len(clk)) if clk[i] and not clk[i - 1]]
    low_edges = [i for i in rising if frame[i - 1] == 0]          # edges a peripheral sees LFRAME# low at
    assert len(low_edges) == 2
    for i in low_edges:
        assert frame[i - 2:i + 2] == [1, 0, 0, 1]                 # low for the tick before and the tick of the edge
    # the rate: from one START to the next, with nothing in between
    period = low_edges[1] - low_edges[0]
    assert period == 31                                           # chip clocks per I/O read, back to back
    print("LCLK %.0f MHz; an I/O read every %d clocks: %.2f million a second"
          % (CLK_HZ / 2e6, period, CLK_HZ / period / 1e6))


def test_over_spi_the_bus_does_not_wait_for_the_host():
    """With the chip's SPI port between driver and chip, the two words of
    a request arrive some 670 clocks apart. The cycle must not start on the
    first and stop in the middle: LCLK keeps its shape throughout."""
    per = Peripheral(lad=LAD, clk=CLK)
    sim = Sim(pads=per.pads, spi=True)
    per.sim = sim
    lpc = LpcHost(sim.host, 0, program(), lad=LAD, clk=CLK)
    start = len(sim.out)
    per.io[0x80], per.mem[0xFFFFFFF0] = 0x12, 0xEA
    assert lpc.io_read(0x80) == 0x12 and lpc.mem_read(0xFFFFFFF0) == 0xEA
    lpc.io_write(0x81, 0x34)
    lpc.mem_write(0x000F0000, 0x56)
    assert per.io[0x81] == 0x34 and per.mem[0x000F0000] == 0x56 and per.contention == 0
    clk = sim.line(CLK)[start:]
    longest = max(len(list(g)) for _, g in __import__("itertools").groupby(clk))
    assert longest == 2                          # one tick, or the two ticks high of a START clock


# ---- writes: the bench peripheral in full, the judge as far as it goes ------------------
@needs_judge
@pytest.mark.parametrize("n", range(3))
def test_writes_reach_the_peripheral_and_sigrok_reports_type_and_address(n):
    content = contents()[n]
    sim, per, lpc = bench()
    for kind, addr, data in content:
        (lpc.io_write if kind == "io" else lpc.mem_write)(addr, data)
    assert per.log == [(k + "_write", a, d) for k, a, d in content]
    assert {a: d for k, a, d in content if k == "io"} == per.io
    assert {a: d for k, a, d in content if k == "mem"} == per.mem
    assert per.contention == 0 and per.aborts == 0
    seen = cycles_of(judge(sim))
    assert len(seen) == len(content)
    for (kind, addr, data), c in zip(content, seen):
        assert c[1] == "Cycle type: %s write" % ("I/O" if kind == "io" else "Memory")
        assert c[2] == "Address: 0x%0*x" % (4 if kind == "io" else 8, addr)
        # The decoder goes on as for a read, so it calls the two DATA clocks
        # "TAR" (and complains when they are not 1111). The nibbles it shows
        # there are the byte, low nibble first.
        tar = [x.split(": ")[1] for x in c[3:] if x.startswith("TAR, cycle") and "expected" not in x]
        assert tar[:2] == [format(data & 15, "04b"), format(data >> 4, "04b")]


# ---- what the judge cannot follow: wait states, error, abort ----------------------------
def test_wait_states_error_and_abort_against_the_bench_peripheral():
    rng = random.Random(SEED + 1)
    waits = []

    def some_waits():
        waits.append([rng.choice([0b0101, 0b0110])] * rng.randrange(0, 8))
        return waits[-1]
    sim, per, lpc = bench(waits=some_waits)
    for _ in range(20):
        kind = rng.choice(["io", "mem"])
        addr, data = rng.randrange(1 << (16 if kind == "io" else 32)), rng.randrange(256)
        (lpc.io_write if kind == "io" else lpc.mem_write)(addr, data)
        assert (lpc.io_read if kind == "io" else lpc.mem_read)(addr) == data
    assert max(map(len, waits)) == 7 and per.contention == 0 and per.aborts == 0

    # an error SYNC (1010) ends the cycle and is told to the host
    sim, per, lpc = bench(sync=0b1010)
    with pytest.raises(LpcError, match="SYNC 1010"):
        lpc.io_read(0x80)
    assert per.contention == 0 and per.aborts == 0

    # nobody answers: after 9 SYNC clocks the cycle is aborted (LFRAME# low
    # for four clocks, LAD driven 1111 for the last two), and the next
    # cycle, to somebody who is there, is in order
    sim, per, lpc = bench(responds=lambda kind, addr: addr != 0x4E)
    per.io[0x2E] = 0x77
    with pytest.raises(LpcError, match="aborted"):
        lpc.io_read(0x4E)
    assert per.aborts == 1 and per.contention == 0
    clk, frame = sim.line(CLK), sim.line(FRAME)
    rising = [i for i in range(1, len(clk)) if clk[i] and not clk[i - 1]]
    low = [i for i in rising if frame[i - 1] == 0]
    assert len(low) == 1 + 4 and low[4] - low[1] == 6           # START, then four clocks in a row
    lad = [sum(sim.line(LAD + b)[i - 1] << b for b in range(4)) for i in low[1:]]
    driven = [sim.oe[i - 1] & 15 for i in low[1:]]
    assert lad == [15] * 4 and driven == [0, 0, 15, 15]
    assert lpc.io_read(0x2E) == 0x77

    # a peripheral that says "wait" for longer than the driver allows is cut off the same way
    sim, per, lpc = bench(waits=lambda: [0b0101] * 9)
    with pytest.raises(LpcError, match="aborted"):
        lpc.io_read(0x2E)
    assert per.aborts == 1 and per.contention == 0


# ---- programs made wrong on purpose ------------------------------------------------------
def changed(old, new):
    assert SOURCE.count(old) == 1, old
    return program(SOURCE.replace(old, new))


WRONG = {
    "START 0001 (reserved) instead of 0000": ("set pins, 0           side 2        ; L  (LAD latch 0000", "set pins, 1           side 2        ; L  (LAD latch 0000"),
    "no 1111 in the host's turn-around": ("set pins, 15          side 2        ; L  TAR, first", "nop                   side 2        ; L  TAR, first"),
    "LFRAME# falls with the rising edge, not before it": ("set pindirs, 15       side 0        ; L  START", "set pindirs, 15       side 2        ; L  START"),
    "bus not released for the peripheral": ("set pindirs, 0        side 2        ; L  TAR, second", "nop                   side 2        ; L  TAR, second"),
}


@needs_judge
@pytest.mark.parametrize("what", sorted(WRONG))
def test_a_wrong_program_is_not_accepted(what):
    content = contents()[0]
    prog = changed(*WRONG[what])
    sim, per, got = run_reads(content, prog)
    try:
        lines = judge(sim)
    except AssertionError as e:                  # the decoder stopped with an exception: not accepted either
        lines = ["decoder failed: " + str(e).strip().splitlines()[-1]]
    assert lines != [x for k, a, d in content for x in read_lines(k, a, d)]
    assert got != [d for _, _, d in content] or what == "no 1111 in the host's turn-around"
    print(what, "->", lines[:6])


@needs_judge
def test_the_judge_wants_lframe_high_a_tick_after_the_edge():
    """Not a wrong program: LFRAME# kept low until LAD changes (half a clock
    longer) is the same cycle for a peripheral, which looks on rising edges.
    The bench peripheral answers it as before. The decoder reads it one
    nibble late: it calls CYCTYPE the START. This is why the program lets
    LFRAME# go one tick after the edge."""
    content = contents()[0]
    prog = changed("out y, 8              side 3", "out y, 8              side 1")
    sim, per, got = run_reads(content, prog)
    assert got == [d for _, _, d in content] and per.contention == 0
    assert per.log == [(k + "_read", a, d) for k, a, d in content]
    lines = judge_or_failure(sim)
    assert lines != [x for k, a, d in content for x in read_lines(k, a, d)]
    assert "Start of cycle for a target" not in lines[:1] or lines[1] != read_lines(*content[0])[1]
    print(lines[:4])


def judge_or_failure(sim):
    try:
        return judge(sim)
    except AssertionError as e:
        return ["decoder failed: " + str(e).strip().splitlines()[-1]]


# ---- the other role: the chip as the peripheral -------------------------------------------
PERIOD = 8                                       # chip clocks per LCLK period of the bench host: 5 MHz


def target_bench(source=SOURCE, period=PERIOD):
    from driver import LpcTarget
    from lpc_peer import HostModel
    hm = HostModel(period=period, lad=LAD, clk=CLK)
    sim = Sim(pads=hm.pads)
    hm.sim = sim
    tgt = LpcTarget(sim.host, 0, assemble(source)["lpc_target"], lad=LAD)
    sim.run(3 * period)
    return sim, hm, tgt


def io_contents():
    rng = random.Random(SEED + 2)
    return [[(rng.randrange(1 << 16), rng.randrange(256)) for _ in range(12)] for _ in range(3)]


def run_target_reads(content, source=SOURCE):
    sim, hm, tgt = target_bench(source)
    seen = []
    for addr, data in content:
        tgt.queue(data)                          # the byte the chip's host wants read
        hm.todo.append(("io_read", addr))
        sim.run(20 * PERIOD)
        seen += tgt.cycles()
    return sim, hm, seen


@needs_judge
@pytest.mark.parametrize("n", range(3))
def test_target_role_reads_are_what_sigrok_reports(n):
    content = io_contents()[n]
    sim, hm, seen = run_target_reads(content)
    assert [(k, a, b, s, tar) for k, a, b, s, tar in hm.done] == \
        [("io_read", a, d, 0, [15, 15]) for a, d in content]      # the bench host got the bytes, SYNC 0000, TAR 1111
    assert seen == [("io_read", a, None) for a, d in content]     # the chip's host learnt the addresses
    assert hm.contention == 0
    assert judge(sim) == [x for a, d in content for x in read_lines("io", a, d)]


@pytest.mark.parametrize("period", [8, 12, 16, 40])
def test_target_role_writes_and_reads_at_several_clock_rates(period):
    rng = random.Random(SEED + 3)
    sim, hm, tgt = target_bench(period=period)
    want_host, want_chip = [], []
    for _ in range(16):
        addr, data = rng.randrange(1 << 16), rng.randrange(256)
        if rng.random() < 0.5:
            hm.todo.append(("io_write", addr, data))
            want_host.append(("io_write", addr, data, 0, [15, 15]))
            want_chip.append(("io_write", addr, data))
        else:
            tgt.queue(data)
            hm.todo.append(("io_read", addr))
            want_host.append(("io_read", addr, data, 0, [15, 15]))
            want_chip.append(("io_read", addr, None))
        sim.run(20 * period)
        assert tgt.cycles() == want_chip[-1:]
    assert [tuple(x) for x in hm.done] == want_host and hm.contention == 0


def test_target_role_is_too_slow_for_a_fast_clock():
    """Six chip clocks a period (6.7 MHz at 40 MHz) is already too fast:
    the answer is late. 33 MHz is out of the question."""
    sim, hm, tgt = target_bench(period=6)
    tgt.queue(0xA7)
    hm.todo.append(("io_read", 0x02E4))
    sim.run(200)
    assert [tuple(x) for x in hm.done] != [("io_read", 0x02E4, 0xA7, 0, [15, 15])]


@needs_judge
def test_a_wrong_target_program_is_not_accepted():
    """The peripheral's turn-around without its 1111."""
    content = io_contents()[0]
    old = "set pins, 15                ;   TAR: 1111 for a clock"
    assert SOURCE.count(old) == 1
    sim, hm, seen = run_target_reads(content, SOURCE.replace(old, "nop                         ;   TAR: 1111 for a clock"))
    lines = judge_or_failure(sim)
    assert lines != [x for a, d in content for x in read_lines("io", a, d)]
    assert [x for x in lines if "expected 1111" in x]
    print(lines[:12])
