"""A program reads the store where it likes (STREAM_RX, LOOK and BYTES).

Two findings of the held-out round (docs/held-out.md, "What the chip would
have needed") are about memory: a machine cannot keep a word aside, and
there is no memory a program can look into. The store's pages and streams
do not answer the second one: a program can run from the store and be fed
from it in order, but it cannot say "the word at this address".

Looking up does. While bit 30 of STREAM_RX is set, each word the machine
pushes is an address, and the store answers with what it has there, into
the same machine's TX FIFO. A program asks with `push` and takes the answer
with `pull`, which waits for it. No instruction is added.
(docs/registers.md, "The store"; the Verilog is compared with this model on
every clock by `store_looks_words_up` in verif/lockstep.)

The last tests are the case the round's `mcs48` session showed not to fit:
the chip as the program memory of an Intel 8048 or 8049, a memory that
must answer any address within 0.4 microseconds. The session's own model
of the processor's bus and sigrok's decoder judge it, unchanged."""
import importlib.util
import pathlib
import random
import shutil
import sys

import pytest

from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.store import STREAM_BYTES_LSB, STREAM_LOOK_LSB, STREAM_RX, MimicStore, StoreBus, StoreHost

ROOT = pathlib.Path(__file__).resolve().parents[2]
LOOK, BYTES, RUN = 1 << STREAM_LOOK_LSB, 1 << STREAM_BYTES_LSB, 1 << 31
ANSWER_CLOCKS = 4            # from the clock of the `push` to the clock in which `pull` has the answer

# Ask for the word at Y, show it on the pads, count Y down.
SHOW = assemble_one("""
.program show
    set y, 9
again:
    mov isr, y
    push block
    pull block
    mov pins, osr
    jmp y-- again
halt:
    jmp halt
""")
PUSH, PULL = 2, 3            # where the two instructions are


class Desk:
    def __init__(self, pads=None, lookup=True):
        self.model = MimicStore(lookup=lookup)
        self.out, self.pcs = [], []
        self.bus = StoreBus(self.model, pads or (lambda: 0), self._trace)
        self.host = StoreHost(self.bus, 4)

    def _trace(self, cycle, out, oe):
        self.out.append(out)
        self.pcs.append(tuple(s.pc for s in self.model.sm))

    def run(self, n):
        self.bus.idle(n)


def showing(d, sm=0, mode=RUN | LOOK, start=True):
    h = d.host
    h.load_program(SHOW, sm)
    c = SMConfig.for_program(SHOW)
    c.set_out_pins(0, 16)
    c.set_out_shift(True, False, 32)
    c.set_in_shift(False, False, 32)
    h.sm_init(sm, c)
    h.sm_set_pindirs(sm, 0, 0xFFFF)
    if start:
        d.bus.write(STREAM_RX, mode | sm << 28)
    h.set_enabled(1 << sm)


def shown(d, sm=0):
    """The values the pads took, in order, after the first."""
    out = [d.out[0]]
    for v in d.out:
        if v != out[-1]:
            out.append(v)
    return out[1:]


def test_a_program_reads_the_word_it_names():
    d, rnd = Desk(), random.Random(1)
    words = rnd.sample(range(1, 1 << 16), 1024)
    d.host.store_write(0, words)
    showing(d)
    d.run(200)
    assert shown(d) == [words[y] for y in range(9, -1, -1)]


def test_the_answer_takes_four_clocks():
    """Part of what is proposed: the machine reads its RX FIFO's word in the
    clock after the push, the macro is read in the next, the TX FIFO is
    written in the third, and the `pull` that waited has the word in the
    fourth."""
    d = Desk()
    d.host.store_write(0, list(range(100, 1124)))
    showing(d)
    d.run(120)
    pcs = [p[0] for p in d.pcs]
    pushes = [i for i in range(1, len(pcs)) if pcs[i] == PULL and pcs[i - 1] == PUSH]     # the clock after a push
    leaves = [i for i in range(1, len(pcs)) if pcs[i] == PULL + 1 and pcs[i - 1] == PULL]
    assert len(pushes) == 10 and len(leaves) == 10
    assert {b - a for a, b in zip(pushes, leaves)} == {ANSWER_CLOCKS}


def test_bytes():
    """BYTES: the address counts bytes, eleven bits; the low bit picks the
    half of the word, and the answer is the byte alone."""
    d, rnd = Desk(), random.Random(2)
    words = [rnd.getrandbits(16) for _ in range(1024)]
    d.host.store_write(0, words)
    showing(d, mode=RUN | LOOK | BYTES)
    d.run(200)
    want = [(words[y >> 1] >> (8 if y & 1 else 0)) & 0xFF for y in range(9, -1, -1)]
    got, seen = d.out, []
    pcs = [p[0] for p in d.pcs]
    for i in range(1, len(pcs)):
        if pcs[i - 1] == PULL + 1 and pcs[i] != PULL + 1:       # the clock after `mov pins, osr`
            seen.append(got[i])
    assert seen == want


def test_only_the_address_bits_count():
    """A program that gathers its address with `in pins` again and again
    leaves older samples above it in the word it pushes."""
    prog = assemble_one("""
    .program high_bits
        pull block
        mov isr, osr
        push block
        pull block
        mov pins, osr
    halt:
        jmp halt
    """)
    for mode, mask, want in ((LOOK, 0x3FF, 0xBEEF), (LOOK | BYTES, 0x7FF, 0xBE)):
        d = Desk()
        d.host.store_write(0x155, [0xBEEF])
        h = d.host
        h.load_program(prog, 0)
        c = SMConfig.for_program(prog)
        c.set_out_pins(0, 16)
        c.set_out_shift(True, False, 32)
        h.sm_init(0, c)
        h.sm_set_pindirs(0, 0, 0xFFFF)
        h.put(0, 0xFFFF0000 | (0xF800 if mode & BYTES else 0xFC00) | (0x155 * 2 + 1 if mode & BYTES else 0x155))
        h.set_enabled(1)
        d.run(6)                                                # the question is in the RX FIFO ...
        d.bus.write(STREAM_RX, RUN | mode)                      # ... before the looking up is switched on
        d.run(12)
        assert d.out[-1] == want


def test_the_register_and_stopping():
    d = Desk()
    d.host.store_write(0, [7] * 16)
    showing(d, start=False)
    d.run(30)
    assert shown(d) == []                                       # nothing answers: the program waits at `pull`
    assert d.model.sm[0].pc == PULL
    d.bus.write(STREAM_RX, RUN | LOOK | BYTES)
    assert d.bus.read(STREAM_RX) == RUN | LOOK | BYTES          # no addresses to count: it runs until it is stopped
    d.run(12)
    assert shown(d) == [7]
    d.bus.write(STREAM_RX, 0)
    assert d.bus.read(STREAM_RX) == 0
    d.run(30)
    assert shown(d) == [7] and d.model.sm[0].pc == PULL         # the second question stays unanswered


def test_the_chip_as_it_was_does_not_know_the_bit():
    """`MimicStore(lookup=False)` is the model of the store before looking
    up was added; the last test uses it as its control."""
    d = Desk(lookup=False)
    d.bus.write(STREAM_RX, RUN | LOOK | BYTES | 5 | 9 << 16)
    assert d.bus.read(STREAM_RX) == RUN | 5 | 9 << 16           # an ordinary stream into words 5 to 8


def test_it_is_what_the_host_could_have_done():
    """The store's rule: what it does to a machine is what a host could have
    done over the bus. Here the host does it by hand: reads the question
    from the RX FIFO, looks in the store, writes the answer to the TX
    FIFO. The machine shows the same."""
    words = random.Random(3).sample(range(1, 1 << 16), 1024)
    a, b = Desk(), Desk()
    for d in (a, b):
        d.host.store_write(0, words)
    showing(a)
    a.run(200)
    showing(b, start=False)
    for _ in range(10):
        while b.host.rx_empty(0):
            pass
        where = b.host.get(0) & 0x3FF
        word = b.host.store_read(where, 1)[0]
        b.host.put(0, word | word << 16)
    b.run(20)
    assert shown(a) == shown(b) == [words[y] for y in range(9, -1, -1)]


def test_a_stream_out_runs_beside_it():
    """The outgoing stream feeds another machine while this one looks
    words up; both get every word."""
    d, rnd = Desk(), random.Random(4)
    words = rnd.sample(range(1, 1 << 16), 1024)
    d.host.store_write(0, words)
    echo = assemble_one(".program echo\n.wrap_target\n pull block\n mov isr, osr\n push block\n.wrap\n")
    d.host.load_program(echo, 1)
    c = SMConfig.for_program(echo)
    c.set_host_width(16)
    d.host.sm_init(1, c)
    d.host.set_enabled(1 << 1)
    showing(d)
    d.host.stream_tx(1, 500, 20)
    got = []
    for _ in range(120):
        if not d.host.rx_empty(1):
            got.append(d.host.get(1) & 0xFFFF)
        d.run(3)                # the host goes first on the bus: one that asks in every clock leaves the store none
    assert got == words[500:520]
    assert shown(d) == [words[y] for y in range(9, -1, -1)]


# --- the round's case: the chip as the program memory of an 8048 or 8049 -------

MCS48_ROM = assemble_one("""
; Pins as the session's `mcs48_mem` has them: BUS on pads 0..7 both ways,
; A8..A11 on input pads 8..11, ALE on input pad 12 (the JMP pin), /PSEN on
; input pad 13, read inverted. Watchdog vector `quiet`.
.program mcs48_rom
.wrap_target
idle:
    mov pindirs, null       ; BUS is not ours
    wait 1 gpio 12          ; ALE high
follow:
    in pins, 12             ; BUS and A8..A11 are followed while ALE is high
    jmp pin follow          ; and kept when it falls: the low twelve bits are the address
    push noblock            ; the store is asked for the byte there
    wait 1 gpio 13          ; /PSEN: this cycle is a fetch
    mov pindirs, !null      ; BUS driven
    pull block              ; the byte (it is on its way: this waits a clock or two)
    mov pins, osr
    wait 0 gpio 13          ; the processor has taken it
.wrap                       ; let go, three clocks after /PSEN rose
public quiet:               ; the watchdog brings a cycle without /PSEN here:
    pull noblock            ; its answer is in the queue and nobody wants it
    jmp idle
""")


def _round():
    run = ROOT / "verif" / "heldout" / "runs" / "mcs48"
    if str(run) not in sys.path:
        sys.path.insert(0, str(run))                # the session's test imports its driver by name
    spec = importlib.util.spec_from_file_location("heldout_mcs48_test", run / "test_mcs48.py")
    mod = importlib.util.module_from_spec(spec)     # the session's own file, unchanged
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.skipif(shutil.which("sigrok-cli") is None, reason="sigrok-cli is not installed")
@pytest.mark.parametrize("part", ["8048", "8049"])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_the_program_memory_of_an_mcs48(part, seed):
    """The processor fetches from addresses the host never hears of, with
    jumps and with cycles that fetch nothing, at the manual's hardest
    limits for the part. 2,048 bytes of program are in the store (an
    8049's whole memory; address bit 11, which chooses the memory bank, is
    not looked at)."""
    T = _round()
    plan, fetched, _, port2, rng = T.draw_stream(T.SEED + seed)
    rom = [rng.getrandbits(8) for _ in range(2048)]
    cpu = T.Processor(part, plan, port2, rng)
    d = Desk(cpu.pads)
    cpu.sim = d
    d.host.store_write(0, [rom[2 * i] | rom[2 * i + 1] << 8 for i in range(1024)])
    T.Mcs48Stream(d.host, 0, MCS48_ROM, wdt_log2=T.BUS_CYCLE[part]["wdt"])      # the session's set-up of the machine
    d.bus.write(STREAM_RX, RUN | LOOK | BYTES)
    d.run(20)
    start = len(cpu.wires)
    cpu.go = True
    while not cpu.done:
        d.run(1)                                    # the host does nothing from here on
    d.run(50)
    data = [rom[a & 0x7FF] for a in fetched]
    assert len(fetched) >= 20 and len({a & 0x7FF for a in fetched}) >= 20
    assert T.sigrok(cpu.wires[start:]) == ["mcs48-1: %04X:%02X" % (a, x) for a, x in zip(fetched, data)]
    assert cpu.seen == [{x} for x in data]          # good from tRD after /PSEN fell until it rose
    assert cpu.clash == 0                           # never on BUS while the processor's address was
    assert cpu.kept <= cpu.t["dr"]                  # and off it within tDR


def _memory(part, seed, host_every=None):
    """One run of the processor against the chip as its memory. Returns the
    fetches whose byte was late or wrong, the number of fetches, and the
    fewest clocks by which a byte was on BUS before it had to be."""
    T = _round()
    plan, fetched, _, port2, rng = T.draw_stream(T.SEED + seed)
    rom = [rng.getrandbits(8) for _ in range(2048)]
    cpu = T.Processor(part, plan, port2, rng)
    driven = []

    def pads():
        driven.append(d.model.pads_oe & 0xFF == 0xFF)
        return cpu.pads()
    d = Desk(pads)
    cpu.sim = d
    d.host.store_write(0, [rom[2 * i] | rom[2 * i + 1] << 8 for i in range(1024)])
    T.Mcs48Stream(d.host, 0, MCS48_ROM, wdt_log2=T.BUS_CYCLE[part]["wdt"])
    d.bus.write(STREAM_RX, RUN | LOOK | BYTES)
    d.run(20)
    start, at = len(cpu.wires), len(driven)
    cpu.go = True
    while not cpu.done:
        if host_every:
            d.bus.read(R.FLEVEL)
            d.run(host_every - 1)
        else:
            d.run(1)
    data = [rom[a & 0x7FF] for a in fetched]
    late = sum(1 for seen, x in zip(cpu.seen, data) if seen != {x})
    t, wires, spare = cpu.t, cpu.wires[start:], []
    fall = t["ll"] + t["la"]
    cycles = [c for c, a in enumerate(plan) if a is not None]
    for c, x in zip(cycles, data):
        k = fall + t["cc"] - 1
        while k > 0 and (wires[c * t["cy"] + k] >> 2 & 0xFF) == x and driven[at + c * t["cy"] + k]:
            k -= 1
        spare.append(fall + t["rd"] - (k + 1))
    return late, len(data), min(spare)


@pytest.mark.skipif(shutil.which("sigrok-cli") is None, reason="sigrok-cli is not installed")
def test_how_much_time_is_to_spare():
    """What docs/registers.md says of the two parts. An 8048's byte is on
    BUS 14 clocks before the processor wants it, whatever the host does.
    An 8049 at the manual's hardest limits has no clock to spare: with the
    host silent every byte is in time; with the host on the bus one clock
    in 16, as often as SPI can be, some answers come a clock later (the
    host goes first) and those fetches are late."""
    quiet = [_memory("8048", s) for s in range(3)]
    assert [q[0] for q in quiet] == [0, 0, 0] and min(q[2] for q in quiet) == 14
    busy = [_memory("8048", s, host_every=16) for s in range(3)]
    assert [b[0] for b in busy] == [0, 0, 0] and min(b[2] for b in busy) >= 13
    quiet = [_memory("8049", s) for s in range(3)]
    assert [q[0] for q in quiet] == [0, 0, 0] and min(q[2] for q in quiet) == 0
    busy = [_memory("8049", s, host_every=16) for s in range(3)]
    assert 0 < sum(b[0] for b in busy) < sum(b[1] for b in busy) // 4


def test_without_the_look_up_the_same_program_answers_nothing():
    """The control: the chip's model as it was. The program waits at `pull`
    for a byte that never comes, and the watchdog takes it back to the
    start; BUS is driven with whatever the latches held."""
    if shutil.which("sigrok-cli") is None:
        pytest.skip("sigrok-cli is not installed")
    T = _round()
    plan, fetched, _, port2, rng = T.draw_stream(T.SEED)
    rom = [rng.getrandbits(8) | 1 for _ in range(2048)]
    cpu = T.Processor("8048", plan, port2, rng)
    d = Desk(cpu.pads, lookup=False)
    cpu.sim = d
    d.host.store_write(0, [rom[2 * i] | rom[2 * i + 1] << 8 for i in range(1024)])
    T.Mcs48Stream(d.host, 0, MCS48_ROM, wdt_log2=T.BUS_CYCLE["8048"]["wdt"])
    d.run(20)
    cpu.go = True
    while not cpu.done:
        d.run(1)
    assert cpu.seen != [{rom[a & 0x7FF]} for a in fetched]
