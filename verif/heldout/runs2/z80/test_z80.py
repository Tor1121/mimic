"""The chip as the bus of a Z80 CPU, judged by sigrok's `z80` decoder.

What runs: `z80.pio` on the reference model (`mimic.sim.Sim`) with the host
driver of `driver.py`. Outside the chip stands a board: a memory of eight
bytes (there are pads for three address lines) and eight input and eight
output ports, enabled by the strobes as the manual's pin descriptions say,
with an access time; a data bus nobody drives carries noise drawn from the
seed, so that a byte taken at the wrong moment is a wrong one.

The waveform of the sixteen pads, one sample a clock, goes to sigrok-cli.
What the decoder reports (for every machine cycle: memory or I/O, read or
write, and the byte) is compared with what the test sent.

Run from the `sw` directory:  python3 -m pytest -q ../verif/heldout/runs2/z80/test_z80.py
"""
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "sw"))
for p in (SW, os.path.join(SW, "tests"), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

from mimic.sim import Sim                                   # noqa: E402
import driver                                               # noqa: E402
from driver import ADDR, DATA, IORQ, M1, MREQ, RD, WR, T_STATES, Z80Bus   # noqa: E402

HAVE = shutil.which("sigrok-cli") is not None
pytestmark = pytest.mark.skipif(not HAVE, reason="sigrok-cli is not installed")

CLK_HZ = 40_000_000
SEED = 0x5A383043                                           # "Z80C"
SEEDS = [SEED, SEED + 1, SEED + 2]


class Board:
    """What is on the wires beside the processor: a memory (/MREQ with /RD
    reads it, /MREQ with /WR writes it) and ports (/IORQ in place of
    /MREQ), addressed by A0..A2. Its data are good `t_acc` clocks after it
    saw the read strobes and the address, and noise before; it lets go the
    clock after it sees /RD high. A write is taken at the rising edge of
    /WR ("WR is used as a clock to the I/O port"), from the bus as it was
    in the clock before the edge. It sees the chip's pads one clock late."""

    def __init__(self, mem, ports, t_acc, rng):
        self.mem, self.ports, self.t_acc, self.rng = list(mem), list(ports), t_acc, rng
        self.sim = None
        self.now = 0
        self.key = None             # (strobes, address) as last seen
        self.since = 0
        self.wr, self.key_wr = False, (False, False, 0)
        self.live = False           # the host's set-up is over (before it the output pads are low)
        self.bus = 0
        self.clash = 0              # clocks in which chip and board both drove the data bus
        self.driving = []           # per clock: the board drives the data bus
        self.written = []           # ("mem" or "io", address, byte) of every write strobe
        self.m1_reads = 0           # reads with /M1 low

    def pads(self):
        m = self.sim.model
        out, oe = m.pads_out, m.pads_oe
        self.now += 1
        noise = self.rng.getrandbits(8)
        addr = (out >> ADDR) & 7
        mreq, iorq, rd, wr = [not (out >> p) & 1 for p in (MREQ, IORQ, RD, WR)]
        key = (mreq, iorq, rd, addr)
        if key != self.key:
            self.key, self.since = key, self.now
        if not self.live:
            mreq = iorq = rd = wr = False
        if self.wr and not wr:                                  # /WR rises: the port's clock
            if self.key_wr[0]:
                self.mem[self.key_wr[2]] = self.bus
                self.written.append(("mem", self.key_wr[2], self.bus))
            if self.key_wr[1]:
                self.written.append(("io", self.key_wr[2], self.bus))
        self.wr, self.key_wr = wr, (mreq, iorq, addr)
        drive = rd and (mreq or iorq)
        self.driving.append(drive)
        if drive and oe & 0xFF:
            self.clash += 1
        if drive and not oe & 0xFF:
            good = self.now - self.since >= self.t_acc
            level = (self.mem[addr] if mreq else self.ports[addr]) if good else noise
        else:
            level = (out & oe | noise & ~oe) & 0xFF             # the chip's level, or a floating bus
        self.bus = level
        return level


def bench(div, mem, ports, rng, progs=None, spi=False, t_acc=None):
    if t_acc is None:
        t_acc = max(1, 3 * div - 3)          # what an op code fetch leaves a memory (REPORT.md)
    board = Board(mem, ports, t_acc, rng)
    sim = Sim(pads=board.pads, spi=spi)
    board.sim = sim
    bus = Z80Bus(sim.host, progs, div=div)
    board.live = True
    return sim, board, bus


def wires(sim, start=0):
    """The sixteen pads, one number a clock: bits 0..7 the data bus (the
    chip's level where it drives, else what the board or nobody put there),
    bits 8..10 A0..A2, 11 /M1, 12 /MREQ, 13 /IORQ, 14 /RD, 15 /WR."""
    return [(o & e | i & ~e) & 0xFF | o & 0xFF00
            for o, e, i in list(zip(sim.out, sim.oe, sim.inp))[start:]]


PADS = ":".join("d%d=%d" % (k, k) for k in range(8)) + ":a0=8:a1=9:a2=10:m1=11:mreq=12:iorq=13:rd=14:wr=15"
TIED = "".join(":a%d=%d" % (k, 13 + k) for k in range(3, 16))      # channels 16..28: always low, not pads
CLASSES = ("memrd", "memwr", "iord", "iowr")


def sigrok(samples, classes=CLASSES, tied=False, rate=CLK_HZ):
    """sigrok-cli's `z80` decoder over `samples`. Returns [(class, text)]
    in the order of the samples at which each annotation begins. sigrok-cli
    does not print an annotation's class, so the decoder is run once for
    each class asked for. `tied`: thirteen more channels that are always
    low are given to the decoder as A3..A15; they are not pads of the chip
    (the decoder reports no address unless it has all sixteen lines)."""
    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
        f.write(b"".join(v.to_bytes(4, "little") for v in samples))
        name = f.name
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    out = []
    try:
        for cls in classes:
            cmd = ["sigrok-cli", "-I", "binary:numchannels=32:samplerate=%d" % rate, "-i", name,
                   "-P", "z80:" + PADS + (TIED if tied else ""), "-A", "z80=" + cls,
                   "--protocol-decoder-samplenum"]
            r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=300)
            assert r.returncode == 0 and "Traceback" not in r.stderr, r.stderr[-2000:]
            for line in r.stdout.splitlines():
                if ": " in line:
                    span, text = line.split(" ", 1)
                    out.append((int(span.split("-")[0]), cls, text.split(": ", 1)[1]))
    finally:
        os.unlink(name)
    return [(cls, text) for _, cls, text in sorted(out)]


def draw(seed, n=60):
    """One content from a seed: what the memory and the input ports hold,
    and a list of machine cycles of every kind at any address."""
    rng = random.Random(seed)
    mem = [rng.getrandbits(8) for _ in range(8)]
    ports = [rng.getrandbits(8) for _ in range(8)]
    cycles = []
    for _ in range(n):
        kind = rng.choice(["fetch", "fetch", "mem_rd", "mem_rd", "mem_wr", "io_rd", "io_wr"])
        c = (kind, rng.randrange(8))
        if kind.endswith("wr"):
            c += (rng.getrandbits(8),)
        cycles.append(c)
    return mem, ports, cycles, rng


def expected(mem, ports, cycles):
    """What the decoder should print for `cycles`, and what the host
    should get, the memory changing as it is written."""
    mem = list(mem)
    lines, reads, writes = [], [], []
    for c in cycles:
        kind, addr = c[0], c[1]
        if kind in ("fetch", "mem_rd"):
            lines.append(("memrd", "%02X" % mem[addr]))
            reads.append(mem[addr])
        elif kind == "io_rd":
            lines.append(("iord", "%02X" % ports[addr]))
            reads.append(ports[addr])
        elif kind == "mem_wr":
            mem[addr] = c[2]
            lines.append(("memwr", "%02X" % c[2]))
            writes.append(("mem", addr, c[2]))
        else:
            lines.append(("iowr", "%02X" % c[2]))
            writes.append(("io", addr, c[2]))
    return lines, reads, writes


# The decoder prints a machine cycle when it sees the next one begin, so every
# run ends with one more cycle, which is not compared.
CLOSING = ("mem_rd", 0)


def play(div, seed, progs=None, spi=False, n=60, group=None):
    mem, ports, cycles, rng = draw(seed, n)
    sim, board, bus = bench(div, mem, ports, rng, progs, spi)
    if group:
        bus.group = group
    start = len(sim.out)                     # the decoder gets the pads from here: set-up is over
    sim.run(20)
    try:
        got = bus.run(cycles, timeout=3000)
        bus.run([CLOSING], timeout=3000)
    except TimeoutError:                     # a broken program may never answer
        got = None
    sim.run(40 * div)
    return (mem, ports, cycles), got, (sim, board, bus), start


@pytest.mark.parametrize("div", [1, 2, 5])            # a CPU clock of 20, 10 and 4 MHz
@pytest.mark.parametrize("seed", SEEDS)
def test_decoder_reads_what_was_sent(div, seed):
    (mem, ports, cycles), got, (sim, board, bus), start = play(div, seed)
    lines, reads, writes = expected(mem, ports, cycles)
    assert sigrok(wires(sim, start)) == lines        # sigrok: every cycle's kind and byte, in order
    assert got == reads                              # the chip took the same bytes
    assert board.written == writes                   # and the board was written what was sent, where
    assert board.clash == 0                          # chip and board never drove the data bus together


def test_addresses_with_the_missing_lines_tied_low():
    """The decoder reports an address only when it is given all sixteen
    address lines. The chip has pads for three. Here the decoder gets
    thirteen more channels that are always low as A3..A15: they are not
    pads, they stand for nothing the chip does. With them it reports the
    address of every cycle."""
    (mem, ports, cycles), got, (sim, board, bus), start = play(2, SEED)
    samples = wires(sim, start)
    assert sigrok(samples, ["addr"]) == []                       # the pads alone: no address is reported
    addrs = sigrok(samples, ["addr"], tied=True)
    assert addrs == [("addr", "%04X" % c[1]) for c in cycles]


# Where each line is low, in half T states from the beginning of the cycle
# (T1's rising edge is 0, its falling edge 1, T2's rising edge 2, ...), as
# the manual's chapter on timing has it; REPORT.md says which of these edges
# are in its text and which only in its figures.
LOW = {
    "fetch": {M1: [(0, 4)], MREQ: [(1, 4), (5, 7)], RD: [(1, 4)]},      # T1 T2 | T3 T4: refresh
    "mem_rd": {MREQ: [(1, 5)], RD: [(1, 5)]},                            # T1 T2 T3
    "mem_wr": {MREQ: [(1, 5)], WR: [(3, 5)]},
    "io_rd": {IORQ: [(2, 7)], RD: [(2, 7)]},                             # T1 T2 TW* T3
    "io_wr": {IORQ: [(2, 7)], WR: [(2, 7)]},
}


@pytest.mark.parametrize("div", [1, 2, 5])
def test_the_figures_edge_by_edge(div):
    """Five cycles, one of each kind, queued together: every pad in every
    clock against the table above, and each cycle beginning in the clock
    after the one before it ended (T states follow each other without a
    gap, as in a processor)."""
    rng = random.Random(SEED)
    mem, ports = [rng.getrandbits(8) for _ in range(8)], [rng.getrandbits(8) for _ in range(8)]
    sim, board, bus = bench(div, mem, ports, rng)
    start = len(sim.out)
    sim.run(20)
    bus.r = 0x2B                                                 # refresh address 3 on A0..A2
    cycles = [("fetch", 5), ("mem_rd", 2), ("mem_wr", 6, 0xA5), ("io_rd", 1), ("io_wr", 3, 0x3C)]
    got = bus.run(cycles)
    sim.run(40 * div)
    assert got == [mem[5], mem[2], ports[1]]
    out, oe = sim.out[start:], sim.oe[start:]
    m1 = [(o >> M1) & 1 for o in out]
    s = m1.index(0)                                              # T1 of the fetch
    assert all((o >> 11) == 0x1F and e == 0 for o, e in zip(out[:s], oe[:s]))      # before: bus at rest
    for c in cycles:
        kind = c[0]
        n = 2 * T_STATES[kind]
        for clock in range(s, s + n * div):
            h = (clock - s) // div                               # which half T state
            o, e = out[clock], oe[clock]
            for pin in (M1, MREQ, IORQ, RD, WR):
                low = any(a <= h < b for a, b in LOW[kind].get(pin, []))
                assert (o >> pin) & 1 == (not low), (kind, h, pin)
            # the address from the beginning of T1; in a fetch the refresh address in T3 and T4
            assert (o >> ADDR) & 7 == (3 if kind == "fetch" and h >= 4 else c[1]), (kind, h)
            if kind.endswith("wr"):
                # the data bus: driven from the falling edge of T1 to the end of the
                # cycle, so before /WR and half a T state after it
                assert e == (0xFF if h >= 1 else 0) and (h < 1 or o & 0xFF == c[2]), (kind, h)
            else:
                assert e == 0, (kind, h)
        s += n * div
    assert all((o >> 11) == 0x1F and e == 0 for o, e in zip(out[s:], oe[s:]))      # after: at rest, bus let go
    assert board.clash == 0 and board.written == [("mem", 6, 0xA5), ("io", 3, 0x3C)]


@pytest.mark.parametrize("div", [1, 2, 5])
def test_the_byte_is_taken_at_the_edge_that_ends_the_read(div):
    """A memory that needs one clock more than a fetch leaves it gives the
    chip noise: the byte is taken at the edge the manual names and not
    later."""
    mem, ports, cycles, rng = draw(SEED)
    cycles = [("fetch", a) for a in range(8)] * 2
    for slower, ok in ((0, True), (1, False)):
        sim, board, bus = bench(div, mem, ports, rng, t_acc=max(1, 3 * div - 3) + slower)
        sim.run(20)
        assert (bus.run(cycles) == [mem[c[1]] for c in cycles]) == ok


# ---------------------------------------------------------------------------
# A program, run. The chip is the bus of a processor, not a processor: what
# to do with a byte it fetched is the host's business. Here the host is a
# Z80 that knows nine instructions, with the op codes of the manual's tables
# (LD r,r' 01 r r'; LD r,n 00 r 110; INC r 00 r 100; LD A,(nn) 3A; LD (nn),A
# 32; IN A,(n) DB; OUT (n),A D3; NOP 00; HALT 76; registers A 111, B 000,
# C 001, D 010, E 011, H 100, L 101; of an address the low byte first) and
# their machine cycles (LD r,n: 4, 3; LD A,(nn) and LD (nn),A: 4, 3, 3, 3;
# for IN and OUT a fetch, a read of n and the I/O cycle of the timing
# chapter). The decoder disassembles what it sees on the pads, and what it
# prints is compared with the program that was drawn.

REGS = {7: "A", 0: "B", 1: "C", 2: "D", 3: "E", 4: "H", 5: "L"}


def draw_program(seed):
    """Eight bytes of memory holding a program of the nine instructions
    that ends in HALT, the input ports, and the program as text."""
    rng = random.Random(seed)
    code, text = [], []
    while len(code) < 7:
        room, pc = 7 - len(code), len(code)
        kind = rng.choice(["ld_r_n", "ld_r_r", "inc", "ld_a_mem", "ld_mem_a", "in", "out", "nop"])
        r, r2 = rng.choice(sorted(REGS)), rng.choice(sorted(REGS))
        n, port = rng.getrandbits(8), rng.randrange(8)
        if kind == "ld_r_n" and room >= 2:
            code += [0x06 | r << 3, n]
            text.append("LD %s,%02Xh" % (REGS[r], n))
        elif kind == "ld_r_r":
            code += [0x40 | r << 3 | r2]
            text.append("LD %s,%s" % (REGS[r], REGS[r2]))
        elif kind == "inc":
            code += [0x04 | r << 3]
            text.append("INC %s" % REGS[r])
        elif kind == "ld_a_mem" and room >= 3:
            nn = rng.randrange(8)
            code += [0x3A, nn, 0]
            text.append("LD A,(%04Xh)" % nn)
        elif kind == "ld_mem_a" and room >= 3 and pc:
            nn = rng.randrange(pc)               # behind the program counter: what is to come is not overwritten
            code += [0x32, nn, 0]
            text.append("LD (%04Xh),A" % nn)
        elif kind == "in" and room >= 2:
            code += [0xDB, port]
            text.append("IN A,(%02Xh)" % port)
        elif kind == "out" and room >= 2:
            code += [0xD3, port]
            text.append("OUT (%02Xh),A" % port)
        elif kind == "nop":
            code += [0x00]
            text.append("NOP")
    code.append(0x76)
    text.append("HALT")
    code += [rng.getrandbits(8) for _ in range(8 - len(code))]
    return code, [rng.getrandbits(8) for _ in range(8)], text, rng


def plain(text):
    """An instruction's text with its numbers as numbers: the decoder writes
    0ACh where this file writes ACh, the same number."""
    return re.sub(r"\b[0-9A-F]+h", lambda m: str(int(m.group()[:-1], 16)), text)


class Host80:
    """The host as the rest of the processor: registers, a program counter
    and the nine instructions. Every byte it works with came over the bus."""

    def __init__(self, bus):
        self.bus, self.pc, self.reg = bus, 0, dict.fromkeys(REGS, 0)
        self.cycles, self.rop, self.wop = [], [], []

    def cycle(self, *c):
        self.cycles.append(c)
        got = self.bus.run([c])
        return got[0] if got else None

    def code(self, kind="mem_rd"):
        self.pc += 1
        return self.cycle(kind, self.pc - 1)

    def step(self):
        """One instruction. False after HALT."""
        op = self.code("fetch")
        r, r2 = (op >> 3) & 7, op & 7
        if op == 0x76:
            return False
        if op == 0x00:
            pass
        elif op >> 6 == 1 and r in REGS and r2 in REGS:
            self.reg[r] = self.reg[r2]
        elif op & 0xC7 == 0x06 and r in REGS:
            self.reg[r] = self.code()
        elif op & 0xC7 == 0x04 and r in REGS:
            self.reg[r] = (self.reg[r] + 1) & 0xFF
        elif op in (0x3A, 0x32):
            nn = self.code()
            nn |= self.code() << 8
            if op == 0x3A:
                self.reg[7] = self.cycle("mem_rd", nn)
                self.rop.append(self.reg[7])
            else:
                self.cycle("mem_wr", nn, self.reg[7])
                self.wop.append(self.reg[7])
        elif op == 0xDB:
            self.reg[7] = self.cycle("io_rd", self.code())
            self.rop.append(self.reg[7])
        elif op == 0xD3:
            self.cycle("io_wr", self.code(), self.reg[7])
            self.wop.append(self.reg[7])
        else:
            raise ValueError("op code %02X" % op)
        return True


@pytest.mark.parametrize("div", [2, 5])
@pytest.mark.parametrize("seed", SEEDS)
def test_decoder_disassembles_the_program_that_ran(div, seed):
    code, ports, text, rng = draw_program(seed)
    sim, board, bus = bench(div, code, ports, rng)
    start = len(sim.out)
    sim.run(20)
    cpu = Host80(bus)
    while cpu.step():
        pass
    bus.run([("fetch", cpu.pc - 1)] * 2)         # halted: "the CPU executes NOPs"; these are not compared
    sim.run(40 * div)
    samples = wires(sim, start)
    assert len(text) >= 3
    instr = [plain(t) for _, t in sigrok(samples, ["instr"])]
    assert instr[:len(text)] == [plain(t) for t in text]         # the program, as text
    assert [t for _, t in sigrok(samples, ["rop"])] == ["%02X" % v for v in cpu.rop]
    assert [t for _, t in sigrok(samples, ["wop"])] == ["%02X" % v for v in cpu.wop]
    assert sigrok(samples, ["warning"]) == []
    lines, reads, writes = expected(code, ports, cpu.cycles)
    assert sigrok(samples)[:len(lines)] == lines and board.written == writes and board.clash == 0


# ---------------------------------------------------------------------------
# Programs made wrong on purpose: {what is wrong: [(program or public label,
# instruction, what replaces it), ...]}

WRONG = {
    "no /RD in a memory read": [("mem_rd", "pull noblock side 5 [1]", "pull noblock side 1 [1]"),
                                ("mem_rd", "irq set 0 side 5 [1]", "irq set 0 side 1 [1]")],
    "/IORQ for /MREQ in a fetch": [("fetch", "nop side 5", "nop side 6"),
                                   ("fetch", "irq set 0 side 5 [1]", "irq set 0 side 6 [1]")],
    "a fetch without strobes": [("fetch", "nop side 5", "nop side 0"),
                                ("fetch", "irq set 0 side 5 [1]", "irq set 0 side 0 [1]")],
    "a write that does not drive the data bus": [("mem_wr", "mov pindirs, !null side 1 [1]", "nop side 1 [1]")],
    "/WR for /RD in an input": [("io_rd", "pull noblock side 6 [1]", "pull noblock side 10 [1]"),
                                ("io_rd", "nop side 6", "nop side 10"),
                                ("io_rd", "irq set 0 side 6 [1]", "irq set 0 side 10 [1]")],
    "an output without /IORQ": [("io_wr", "pull noblock side 10 [1]", "pull noblock side 8 [1]"),
                                ("io_wr", "nop side 10 [1]", "nop side 8 [1]"),
                                ("io_wr", "irq set 1 side 10", "irq set 1 side 8")],
}
# Wrong where the decoder cannot see it: the wires are as they should be,
# and the chip takes the byte a T state after the edge. (Half a T state
# late, at two clocks a tick, still finds the byte: the synchroniser shows
# the pads two clocks back, and the board holds its data for one clock.)
LATE = [(".program z80_sample", "wait 1 irq 0", "wait 1 irq 0 [2]")]


def broken(changes):
    """z80.pio with some instructions replaced, assembled."""
    lines = open(os.path.join(HERE, "z80.pio")).read().splitlines()
    clean = [" ".join(line.split(";")[0].split()) for line in lines]
    for where, old, new in changes:
        top = clean.index(where if where.startswith(".") else "public %s:" % where)
        k = clean.index(old, top)
        lines[k] = clean[k] = "    " + new
        clean[k] = new
    return driver.programs("\n".join(lines) + "\n")


@pytest.mark.parametrize("name", sorted(WRONG))
def test_a_wrong_program_is_not_accepted(name):
    (mem, ports, cycles), got, (sim, board, bus), start = play(2, SEED, progs=broken(WRONG[name]))
    lines, reads, writes = expected(mem, ports, cycles)
    seen = sigrok(wires(sim, start))
    assert seen != lines                                         # the decoder itself says no
    # and of the cycles of the kind that was broken it reads none as sent (two are
    # allowed to come out right by chance: a floating bus is noise)
    hit = [k for k, c in enumerate(cycles) if c[0] == WRONG[name][0][0]]
    assert len(hit) >= 5
    assert sum(1 for k in hit if seen[k:k + 1] == lines[k:k + 1]) <= 2


def test_what_the_decoder_cannot_see():
    """The byte taken a T state late: the pads are as they should be
    and the decoder is content, but the chip took noise. That is caught by
    comparing what the host got, not by sigrok."""
    (mem, ports, cycles), got, (sim, board, bus), start = play(2, SEED, progs=broken(LATE))
    lines, reads, writes = expected(mem, ports, cycles)
    assert sigrok(wires(sim, start)) == lines
    assert got != reads and sum(1 for a, b in zip(got, reads) if a == b) <= len(reads) // 4


def test_slow_host_over_spi():
    """The host behind the chip's SPI port, at the real clock ratio. It is
    far slower than the bus: the cycles of a group still follow each other
    without a gap, and between groups the bus rests."""
    (mem, ports, cycles), got, (sim, board, bus), start = play(2, SEED + 3, spi=True)
    lines, reads, writes = expected(mem, ports, cycles)
    assert sigrok(wires(sim, start)) == lines and got == reads
    assert board.written == writes and board.clash == 0


# ---------------------------------------------------------------------------
# The second role: the chip answers. Two chips on one set of wires: one is
# the processor's bus as above, the other (`z80_rom`) a memory of 32 bytes
# that is only read, its content in the store. There is no board: what
# neither chip drives is noise.

class Pair:
    def __init__(self, div, content, rng, progs=None):
        self.rng, self.wires, self.clash, self.level = rng, [], 0, 0xF800
        self.rom_drives = []
        self.rom = Sim(pads=self.rom_pads)
        self.cpu = Sim(pads=self.cpu_pads)
        self.bus = Z80Bus(self.cpu.host, div=div)
        self.memory = driver.Z80Rom(self.rom.host, content, progs)
        self.start = len(self.wires)

    def cpu_pads(self):
        """Once a clock of the processor's chip: the wires as they are now,
        for both chips, and the memory's chip runs the same clock."""
        c, m = self.cpu.model, self.rom.model
        noise = self.rng.getrandbits(8)
        data = (c.pads_out & c.pads_oe | m.pads_out & m.pads_oe | noise & ~(c.pads_oe | m.pads_oe)) & 0xFF
        self.clash += bool(c.pads_oe & m.pads_oe & 0xFF)
        self.rom_drives.append(m.pads_oe & 0xFF)
        self.level = data | c.pads_out & 0xFF00
        self.wires.append(self.level)
        self.rom.run(1)
        return data

    def rom_pads(self):
        w = self.level
        z = driver.Z80Rom                       # A0..A2 from the processor, A3 and A4 low
        return (w & 0xFF | ((w >> ADDR) & 7) << z.A | ((w >> MREQ) & 1) << z.SEL
                | ((w >> RD) & 1) << z.NRD | ((w >> WR) & 1) << z.NWR)


def play_pair(div, seed, progs=None, n=60):
    rng = random.Random(seed)
    content = [rng.getrandbits(8) for _ in range(32)]
    cycles = []
    for _ in range(n):
        kind = rng.choice(["fetch", "fetch", "mem_rd", "mem_rd", "mem_wr", "io_rd", "io_wr"])
        cycles.append((kind, rng.randrange(8)) + ((rng.getrandbits(8),) if kind.endswith("wr") else ()))
    pair = Pair(div, content, rng, progs)
    pair.cpu.run(20)
    got = pair.bus.run(cycles)
    pair.bus.run([CLOSING])
    pair.cpu.run(40 * div)
    return content, cycles, got, pair


@pytest.mark.parametrize("seed", SEEDS)
def test_the_chip_answers_as_a_rom(seed):
    """A processor at 4 MHz (ticks of five clocks) fetches and reads from
    the chip's 32 bytes. The decoder reports the bytes of the store at the
    addresses read, and the processor's chip took the same. The memory
    stays off the bus in inputs, outputs and writes."""
    content, cycles, got, pair = play_pair(5, seed)
    samples = pair.wires[pair.start:]
    rd = [k for k, c in enumerate(cycles) if c[0] in ("fetch", "mem_rd")]
    seen = sigrok(samples)
    assert len(seen) == len(cycles)
    assert [seen[k] for k in rd] == [("memrd", "%02X" % content[cycles[k][1]]) for k in rd]
    reads = [c for c in cycles if c[0] in driver.READS]
    assert [g for g, c in zip(got, reads) if c[0] != "io_rd"] == [content[c[1]] for c in reads if c[0] != "io_rd"]
    assert pair.clash == 0
    assert [seen[k] for k, c in enumerate(cycles) if c[0].endswith("wr")] == \
        [("memwr" if c[0] == "mem_wr" else "iowr", "%02X" % c[2]) for c in cycles if c[0].endswith("wr")]
    # it drives only while /RD and /MREQ are low, and a little after (the synchroniser)
    for k, w in enumerate(samples):
        if pair.rom_drives[pair.start + k]:
            assert any(not (s >> RD) & 1 and not (s >> MREQ) & 1 for s in samples[max(0, k - 4):k + 1])


def test_the_rom_s_limit():
    """At 5 MHz (ticks of four clocks) the byte comes too late for an op
    code fetch: it is on the wire eleven clocks after /RD, and the fetch
    takes it after twelve less the two of the processor chip's own
    synchroniser. (A read that is no fetch has half a T state more and
    still gets its byte.)"""
    content, cycles, got, pair = play_pair(4, SEED, n=30)
    reads = [c for c in cycles if c[0] in driver.READS]
    fetched = [(g, content[c[1]]) for g, c in zip(got, reads) if c[0] == "fetch"]
    assert sum(g != want for g, want in fetched) >= len(fetched) - 2
    plain_reads = [(g, content[c[1]]) for g, c in zip(got, reads) if c[0] == "mem_rd"]
    assert all(g == want for g, want in plain_reads)


def test_a_wrong_rom_is_not_accepted():
    """A memory that takes its address from the wrong lines."""
    progs = broken([(".program z80_rom", "in pins, 5", "in pins, 2")])
    content, cycles, got, pair = play_pair(5, SEED, progs)
    rd = [k for k, c in enumerate(cycles) if c[0] in ("fetch", "mem_rd")]
    seen = sigrok(pair.wires[pair.start:])
    assert [seen[k] for k in rd] != [("memrd", "%02X" % content[cycles[k][1]]) for k in rd]
