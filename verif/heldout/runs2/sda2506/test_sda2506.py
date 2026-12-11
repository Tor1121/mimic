"""The SDA 2506-5 controller on the reference model, judged by sigrok's
`sda2506` decoder and by a memory written from the data sheet.

Run from the `sw` directory of the repository:

    export SIGROKDECODE_DIR=... LD_LIBRARY_PATH=...     # the round's decoders
    python3 -m pytest -q ../verif/heldout/runs2/sda2506/test_sda2506.py

What is compared with what:

- The chip (sda2506.pio on machine 0) drives CE and PHI, and D for the
  control words. `sda2506_peer.Memory` is the memory on the other end of
  the three wires: it answers reads, reprograms itself, and writes down
  every time of the data sheet that was not kept.
- sigrok's decoder reads the three wires, one sample a chip clock, and
  must report every command the test sent, in order: the address of every
  read, every erase with its address, every write with its address and
  data. No warnings.
- The bytes of the reads are sent by the memory, not by the chip. The
  chip's own reading of them must be the memory's content. What the
  decoder prints for them is a separate matter: see `judge_byte`.
- Three contents drawn from SEED, at the chip's 40 MHz and at the data
  sheet's fastest clock.
- Programs made wrong on purpose are not accepted.
"""
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
for p in (SW / "tests", SW, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest                              # noqa: E402

import driver as D                         # noqa: E402
import sda2506_peer as P                   # noqa: E402
import sigrok                              # noqa: E402
from mimic.sim import Sim                  # noqa: E402
from sigrok import decode, pack            # noqa: E402

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

SEED = 20261211
CLK_HZ = 40_000_000                        # the chip's clock; one sample a clock goes to sigrok
SLOW_HZ = 4_000_000                        # a chip clock at which the long tests stay short
PIN_D, PIN_CLK, PIN_CE = 0, 1, 2
SOURCE = D.PIO.read_text()


# ---- the bench ------------------------------------------------------------------
class Bench:
    def __init__(self, content, clk_hz=CLK_HZ, tick=2.5e-6, text=None, spi=False, quick=False, **kw):
        """`quick`: a memory that programs ten times as fast as the data
        sheet's (1 to 2 ms), and a controller that gives it 1.5 ms: for the
        tests that are not about that time, to keep them short."""
        self.clk_hz = clk_hz
        self.mem = P.Memory(pin_d=PIN_D, pin_clk=PIN_CLK, clk_hz=clk_hz, content=content)
        if quick:
            self.mem.t_prog = tuple(t // 10 for t in self.mem.t_prog)
            kw["t_prog"] = 1.5e-3
        self.sim = Sim(pads=self.mem.pads, spi=spi)
        self.mem.sim = self.sim
        self.ctl = D.Controller(self.sim.host, D.programs(text)["sda2506"], pin_d=PIN_D, pin_clk=PIN_CLK,
                                clk_hz=clk_hz, tick=tick, **kw)
        self.want = list(content)          # what the memory must hold, by this test's own book
        self.sent = []                     # what the decoder must report
        self.reads = []                    # (address, what the chip read)

    def wait(self, limit=200):
        for _ in range(limit):
            if self.ctl.idle():
                return
            self.sim.run(int(self.clk_hz * 1e-3))
        raise AssertionError("the controller does not come to rest")

    def do(self, op):
        kind, a = op[0], op[1]
        if kind == "read":
            self.ctl.start_read(a)
            self.wait()
            assert not self.ctl.host.rx_empty(self.ctl.sm), "a read brought nothing back"
            self.reads.append((a, self.ctl.result()))
        elif kind == "erase":
            self.ctl.erase(a)
            self.want[a] = 0xFF
        elif kind == "write":
            self.ctl.write(a, op[2])
            self.want[a] &= op[2]
        elif kind == "reprogram":
            self.ctl.reprogram(a, op[2])
            self.want[a] = op[2]
        self.sent.append(op + (self.want[a],) if kind == "read" else op)
        self.wait()

    def wires(self, step=1, phase=0):
        """PHI, D and CE as they are on the wires, one sample a chip clock
        (or every `step` clocks, as a slower instrument sees them)."""
        s = self.sim
        return [w[phase::step] for w in (s.line(PIN_CLK), s.line(PIN_D), s.line(PIN_CE))]

    def judge(self, step=1, phase=0):
        clk, d, ce = self.wires(step, phase)
        return decode(pack(clk, d, ce), int(self.clk_hz) // step, "sda2506:clk=0:d=1:ce=2",
                      "sda2506=cmd:databyte:warning", channels=3)

    def judge_bits(self):
        clk, d, ce = self.wires()
        return [int(b) for b in decode(pack(clk, d, ce), int(self.clk_hz), "sda2506:clk=0:d=1:ce=2",
                                       "sda2506=cmdbit", channels=3)]


def judge_byte(b):
    """What the decoder prints for a byte the memory sends, at one sample a
    chip clock. The decoder takes D in the very sample in which PHI falls.
    The data sheet's memory puts a bit on D *after* that edge (tDD), so
    the decoder sees the level of before: first the pull-up, then bits
    D0 to D6. This is the decoder's reading and not the chip's doing: the
    chip only makes the pulses. `test_a_slower_instrument_reads_the_bytes_right`
    shows the same wires read right by the same decoder."""
    return ((b << 1) | 1) & 0xFF


def expected(sent, byte=judge_byte):
    """The decoder's lines for a list of commands (the order and the words
    are the decoder's)."""
    out = []
    for op in sent:
        a = "%02X" % op[1]
        if op[0] == "read":
            out += ["addr: " + a, "CB: 00", "read: " + a, "read", "%02X" % byte(op[2])]
        if op[0] in ("erase", "reprogram"):
            out += ["addr: " + a, "CB: 01", "Erase: " + a]
        if op[0] in ("write", "reprogram"):
            d = "%02X" % op[2]
            out += ["addr: " + a, "CB: 01", "data: " + d, "Write to %s: %s" % (a, d)]
    return out


def control_bits(sent):
    """Every bit the chip enters, in order (the decoder's "command bits")."""
    out = []
    for op in sent:
        if op[0] == "read":
            out += D.read_bits(op[1])
        elif op[0] == "erase":
            out += D.erase_bits(op[1])
        else:
            out += D.write_bits(op[1], op[2])
    return out


def content(rng, extra=0):
    """One content: what the memory holds, and what is done to it. Every
    kind of command; one address is read before and after."""
    mem = [rng.randrange(256) for _ in range(D.WORDS)]
    a = rng.sample(range(D.WORDS), 5 + 3 * extra)
    ops = [("read", a[0]),
           ("reprogram", a[0], rng.randrange(256)),
           ("write", a[1], rng.randrange(256)),
           ("erase", a[2]),
           ("read", a[0]), ("read", a[1]), ("read", a[2]), ("read", a[3]), ("read", a[4])]
    for k in range(extra):
        x, y, z = a[5 + 3 * k:8 + 3 * k]
        ops += [("reprogram", x, rng.randrange(256)), ("erase", y), ("write", y, rng.randrange(256)),
                ("write", z, rng.randrange(256)), ("write", z, rng.randrange(256)),
                ("read", x), ("read", y), ("read", z)]
    return mem, ops


def drawn(k, extra=0):
    rng = random.Random(SEED)
    for _ in range(k + 1):
        c = content(rng, extra)
    return c


def run(mem, ops, **kw):
    b = Bench(mem, **kw)
    for op in ops:
        b.do(op)
    b.sim.run(int(b.clk_hz * 50e-6))
    return b


def all_right(b):
    """Everything this file asks of a run."""
    assert b.mem.faults == [] and b.mem.contention == 0          # the data sheet's times, by the memory's watch
    assert b.mem.mem == b.want                                   # the memory holds what it should
    assert [v for _, v in b.reads] == [op[2] for op in b.sent if op[0] == "read"]   # the chip read what is there
    assert b.judge() == expected(b.sent)                         # sigrok: every command, no warning
    assert b.judge_bits() == control_bits(b.sent)
    assert [e[:3] for e in b.mem.log] == deeds(b.sent)           # and the memory did exactly these things


def deeds(sent):
    """What the memory must have been made to do, in its own words."""
    out = []
    for op in sent:
        if op[0] == "read":
            out.append(("read", op[1], op[2]))
        if op[0] in ("erase", "reprogram"):
            out.append(("erase", op[1], None))
        if op[0] in ("write", "reprogram"):
            out.append(("write", op[1], op[2]))
    return out


# ---- three contents from a seed -----------------------------------------------------
@pytest.mark.parametrize("k", range(3))
def test_contents_at_40_mhz(k):
    """The chip's clock 40 MHz, a tick 2.5 us: PHI high 2.5 us, low 5 us,
    133,333 control bits a second, the data sheet's fastest."""
    mem, ops = drawn(k)
    b = run(mem, ops)
    all_right(b)
    assert any(op[0] == "read" and mem[op[1]] != op[2] for op in b.sent)     # reprogramming was seen by a read


@pytest.mark.parametrize("k", range(3))
def test_longer_contents_at_4_mhz(k):
    """The same wire from a chip clocked at 4 MHz (a tick is ten clocks),
    with more commands in each content."""
    mem, ops = drawn(k, extra=1)
    all_right(run(mem, ops, clk_hz=SLOW_HZ))


# ---- the times on the wire ----------------------------------------------------------
def runs_of(wave):
    out = []
    for v in wave:
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return out


def test_the_fastest_clock_of_the_data_sheet():
    """Divider 100 at 40 MHz: every PHI pulse is 100 clocks (2.5 us), the
    low between two bits of a control word 200 clocks (5 us), and CE is
    low for an erase 600,300 clocks (15 ms) and for a read 2,900 (72.5 us)."""
    mem, _ = drawn(0)
    b = run(mem, [("read", 0x55), ("erase", 0x2A), ("read", 0x2A)])
    all_right(b)
    clk, d, ce = b.wires()
    phi = runs_of(clk)
    assert {n for v, n in phi if v} == {100}
    assert min(n for v, n in phi[1:-1] if not v) == 200
    assert sorted(n for v, n in runs_of(ce)[1:-1] if not v) == [2900, 2900, 600300]
    assert sum(v for v, _ in phi) == 8 + 8 + 8 + 1 + 8 + 8


def test_a_slower_instrument_reads_the_bytes_right():
    """What the decoder makes of the bytes the memory sends depends on
    the instrument, and on nothing the chip does. At one sample a clock
    (40 MHz) it takes D in the very sample in which PHI falls, and prints
    every byte one place on (`judge_byte`). Given the same wires as an
    instrument of 800 kHz records them (every 50th sample, whichever), it
    looks later and prints the bytes the memory sent, although this
    memory answers as late as the data sheet allows (2.5 us)."""
    rng = random.Random(SEED + 10)
    mem = [rng.randrange(256) for _ in range(D.WORDS)]
    b = run(mem, [("read", a) for a in [0, 127] + rng.sample(range(1, 127), 6)])
    all_right(b)                                                 # at 40 MHz: the commands, and the bytes one place on
    for phase in (0, 7, 25, 49):
        assert b.judge(step=50, phase=phase) == expected(b.sent, byte=lambda v: v)


def test_through_the_spi_port():
    """The same driver with the chip's SPI port between it and the model."""
    mem, ops = drawn(2)
    all_right(run(mem, ops, clk_hz=SLOW_HZ, spi=True, quick=True))


# ---- programs made wrong on purpose ------------------------------------------------
def wrong(old, new):
    assert SOURCE.count(old) == 1, old
    return SOURCE.replace(old, new)


LOOP = """    out pins, 1       side 2      ; the bit, one tick before PHI rises (2 before it falls)
    nop               side 3      ; PHI high for one tick
    jmp y-- ctl       side 2      ; PHI falls; the bit stays one tick more
"""
WRONG = {
    "one control bit too many": wrong(
        "    jmp y-- ctl       side 2      ; n = 0: nothing to enter\n    jmp enable        side 2\n",
        "    nop               side 2\n    nop               side 2\n"),
    "one control bit too few": wrong(
        "    jmp y-- ctl       side 2      ; n = 0: nothing to enter\n",
        "    jmp y-- less      side 2\nless:\n    jmp y-- ctl       side 2\n"),
    "no clock in the control word": wrong("    nop               side 3      ; PHI high for one tick",
                                          "    nop               side 2"),
    "CE low while the control word goes in": wrong(LOOP, LOOP.replace("side 2", "side 0").replace("side 3", "side 1")),
    "always erase, never write": wrong("    out pins, 1       side 2      ; D as it must be while CE falls",
                                       "    out null, 1       side 2"),
    "CE falls only as the first pulse of a read rises": wrong("    set x, 7          side 0 [1]",
                                                              "    set x, 7          side 2 [1]"),
    "seven pulses in a read": wrong("    set x, 7          side 0 [1]", "    set x, 6          side 0 [1]"),
    "nine pulses in a read": wrong("    set x, 7          side 0 [1]", "    set x, 8          side 0 [1]"),
    "no start pulse": wrong("    nop               side 1      ; the start pulse", "    nop               side 0      ;"),
    "the bit changes as PHI falls": wrong(
        LOOP, "    nop               side 3\n    out pins, 1       side 2\n    jmp y-- ctl       side 2\n"),
    "D not let go in a read": wrong("    set pindirs, 0    side 2 [1]", "    nop               side 2 [1]"),
    "D read as PHI falls": wrong(
        "    in pins, 1        side 1      ; PHI rises.", "    nop               side 1      ;").replace(
        "    jmp x-- bit       side 0 [1]", "    in pins, 1        side 0\n    jmp x-- bit       side 0").replace(
        "    in pins, 1        side 0      ; D7,", "    in null, 1        side 0      ;"),
}
# The ones the decoder accepts: they are about a time the data sheet asks
# for, about a pulse after the eighth, or about what the chip takes in,
# and the decoder looks at none of these. The memory model's watch and
# the chip's own reads catch them.
ONLY_THE_MEMORY_SEES = {"CE falls only as the first pulse of a read rises", "D read as PHI falls",
                        "nine pulses in a read"}

OPS = [("read", 0x15), ("write", 0x15, 0x0F), ("reprogram", 0x4C, 0xA6), ("read", 0x15), ("read", 0x4C)]


def verdicts(text):
    """(accepted by the decoder, accepted by the memory and the read-back)"""
    mem, _ = drawn(0)
    b = Bench(mem, clk_hz=SLOW_HZ, text=text, quick=True)
    book, meant = list(mem), []                    # what the commands were meant to put on the wire
    for op in OPS:
        if op[0] == "write":
            book[op[1]] &= op[2]
        elif op[0] == "reprogram":
            book[op[1]] = op[2]
        meant.append(op + (book[op[1]],) if op[0] == "read" else op)
    try:
        for op in OPS:
            b.do(op)
        hung = False
    except AssertionError:
        hung = True                                # a read that brings nothing back, for instance
    b.sim.run(200)
    judge = b.judge() == expected(meant) and b.judge_bits() == control_bits(meant)
    memory = (not hung and b.mem.faults == [] and b.mem.contention == 0 and b.mem.mem == book
              and [v for _, v in b.reads] == [op[2] for op in meant if op[0] == "read"])
    return judge, memory, b


def test_the_right_program_is_accepted_on_this_bench():
    judge, memory, _ = verdicts(None)
    assert judge and memory


@pytest.mark.parametrize("name", sorted(WRONG))
def test_wrong_programs(name):
    judge, memory, b = verdicts(WRONG[name])
    assert not memory, name                        # never accepted by the memory and the read-back
    assert judge == (name in ONLY_THE_MEMORY_SEES), (name, b.judge(), expected(b.sent), b.mem.faults)


# ---- the other role: the chip as the memory ------------------------------------------
class Pair:
    """Two modelled chips on the three wires, clock for clock: one is the
    controller (sda2506), the other the memory (sda2506_mem_read and
    sda2506_mem_prog, the bytes in its store). D is a wired AND with a
    pull-up, PHI has a pull-down and CE a pull-up. The memory chip's host
    is asked once every 0.1 ms whether there is something to reprogram;
    the clocks its bus accesses take are not on the recording."""

    def __init__(self, content, clk_hz=CLK_HZ, tick=2.5e-6, text=None, t_prog=15e-3):
        self.clk_hz = clk_hz
        self.wire, self.both = [], 0
        self.msim = Sim(pads=self.mem_pads)
        self.csim = Sim(pads=self.ctl_pads)
        self.mem = D.MemoryChip(self.msim.host, D.programs(text), pin_d=PIN_D, content=content)
        self.ctl = D.Controller(self.csim.host, pin_d=PIN_D, pin_clk=PIN_CLK, clk_hz=clk_hz, tick=tick, t_prog=t_prog)
        self.want, self.sent, self.reads = list(content), [], []

    def levels(self):
        c, m = self.csim, self.msim
        co, ce = (c.out[-1], c.oe[-1]) if c.out else (0, 0)
        mo, me = (m.out[-1], m.oe[-1]) if m.out else (0, 0)
        phi = (co >> PIN_CLK) & 1 if (ce >> PIN_CLK) & 1 else 0
        cel = (co >> PIN_CE) & 1 if (ce >> PIN_CE) & 1 else 1
        dc = (co >> PIN_D) & 1 if (ce >> PIN_D) & 1 else 1
        dm = (mo >> PIN_D) & 1 if (me >> PIN_D) & 1 else 1
        self.both += (ce >> PIN_D) & (me >> PIN_D) & 1 & (dc ^ dm)       # one drives high, one low
        return phi, cel, dc & dm

    def ctl_pads(self):
        self.msim.run(1)                               # the memory chip's clock
        phi, cel, d = self.levels()
        self.wire.append((phi, d, cel))
        return d << PIN_D | phi << PIN_CLK | cel << PIN_CE

    def mem_pads(self):
        phi, cel, d = self.levels()
        return d << PIN_D | phi << PIN_CLK | cel << PIN_CE

    def wait(self):
        for _ in range(2000):
            if self.ctl.idle():
                return
            self.csim.run(int(self.clk_hz * 1e-4))
            self.mem.service()
        raise AssertionError("the controller does not come to rest")

    do = Bench.do
    sim = property(lambda self: self.csim)

    def judge(self, step=1, phase=0, what="cmd:databyte:warning"):
        clk, d, ce = [w[phase::step] for w in zip(*self.wire)]
        return decode(pack(clk, d, ce), int(self.clk_hz) // step, "sda2506:clk=0:d=1:ce=2",
                      "sda2506=" + what, channels=3)

    def answer_delays(self):
        """Clocks from each trailing edge of PHI with CE low to the next
        change of D, where D changes before PHI rises again."""
        clk, d, ce = zip(*self.wire)
        out, since = [], None
        for i in range(1, len(clk)):
            if clk[i - 1] and not clk[i] and not ce[i]:
                since = i
            elif clk[i] or ce[i]:
                since = None
            if since is not None and d[i] != d[i - 1]:
                out.append(i - since)
                since = None
        return out


def pair_right(p, mem_ops=True):
    assert p.both == 0                                           # nobody drives against the other
    assert [v for _, v in p.reads] == [op[2] for op in p.sent if op[0] == "read"]   # the controller read the bytes
    assert p.mem.content() == p.want                             # the store holds what the memory should
    assert p.mem.done == [x for x in deeds(p.sent) if x[0] != "read"]
    assert p.judge() == expected(p.sent)                         # sigrok: every command (the bytes: see judge_byte)


@pytest.mark.parametrize("k", range(3))
def test_memory_role_reads_at_40_mhz(k):
    """The chip answers reads from its store, by itself. D follows PHI's
    trailing edge by 3 clocks (75 ns; the data sheet allows 2.5 us)."""
    rng = random.Random(SEED + 1 + k)
    mem = [rng.randrange(256) for _ in range(D.WORDS)]
    p = Pair(mem)
    for a in [0, 127] + rng.sample(range(1, 127), 4):
        p.do(("read", a))
    p.csim.run(400)
    pair_right(p)
    delays = p.answer_delays()
    assert delays and max(delays) <= 4, delays
    # At one sample a clock the decoder takes D in the sample in which PHI
    # falls, three clocks before this memory's bit, and prints every byte
    # one place on (judge_byte, in pair_right above). Given the wires as
    # an instrument of 2 MHz records them (every 20th sample, whichever),
    # it prints the bytes as they are.
    for phase in (0, 1, 2, 3, 11, 19):
        assert p.judge(step=20, phase=phase) == expected(p.sent, byte=lambda v: v)


@pytest.mark.parametrize("k", range(3))
def test_memory_role_contents(k):
    """Every kind of command between two chips (clocked at 4 MHz, to keep
    the 15 ms of an erase short on this bench): the bytes are in the
    memory chip's store, its host changes them when the wire says so."""
    mem, ops = drawn(k)
    p = Pair(mem, clk_hz=SLOW_HZ)
    for op in ops:
        p.do(op)
    p.csim.run(200)
    pair_right(p)
    assert max(p.answer_delays()) <= 4                 # 1 us at this clock


def test_memory_role_reprogram_at_40_mhz():
    """One erase and write between two chips at 40 MHz, with the data
    sheet's times: the byte is changed in the store by the memory chip's
    host while CE is low, and the next read brings it."""
    mem, _ = drawn(1)
    a = 0x5B
    p = Pair(mem)
    for op in (("read", a), ("reprogram", a, mem[a] ^ 0xA5), ("read", a)):
        p.do(op)
    p.csim.run(400)
    pair_right(p)
    assert [v for _, v in p.reads] == [mem[a], mem[a] ^ 0xA5]


MEM_WRONG = {
    "the address one place off": ("    out null, 24\n    out y, 7                      ; the address",
                                  "    out null, 23\n    out y, 7"),
    "the byte not inverted for the open drain": ("    mov isr, !osr ", "    mov isr, osr  "),
    "the bits stay where they are": ("    in isr, 1                     ; (the byte turns by one place)", "    nop"),
    "erase and write taken for each other": ("    in pins, 1                    ; D, as it has stood since CE fell",
                                             "    in null, 1"),
}


@pytest.mark.parametrize("name", sorted(MEM_WRONG))
def test_wrong_memory_programs(name):
    old, new = MEM_WRONG[name]
    mem, _ = drawn(0)
    p = Pair(mem, clk_hz=SLOW_HZ, text=wrong(old, new), t_prog=1.5e-3)
    for op in OPS:
        p.do(op)
    p.csim.run(200)
    with pytest.raises(AssertionError):
        pair_right(p)


def test_a_memory_that_answers_too_early_is_what_the_decoder_reads_right():
    """Against the data sheet: a memory that puts each bit out at the
    *leading* edge of the pulse. The decoder, which at one sample a clock
    looks at D where PHI falls, then prints the bytes without the shift.
    (The controller, which reads after the trailing edge, cannot tell
    this memory from a right one.) This is the measure of the judge, and
    the programs of this run were not made to do it: the data sheet says
    trailing edge."""
    mem, _ = drawn(0)
    p = Pair(mem, text=wrong(
        "    wait 0 pin 1                  ; the trailing edge of a pulse ...\n"
        "    mov pindirs, isr              ; ... puts the next bit on D: D0 after the first\n"
        "    in isr, 1                     ; (the byte turns by one place)\n",
        "    mov pindirs, isr\n    in isr, 1\n    wait 0 pin 1\n"))
    for a in (3, 60, 126):
        p.do(("read", a))
    p.csim.run(400)
    assert [v for _, v in p.reads] == [mem[a] for a in (3, 60, 126)]
    assert p.judge() == expected(p.sent, byte=lambda v: v)
