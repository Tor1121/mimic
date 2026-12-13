"""A program writes the store where it likes (STREAM_RX, LOOK with WRITES).

The second held-out round (docs/held-out-2.md, "Results") found one thing
missing three times: a program can read the store at an address it names,
but it cannot write it there. The chip could be a memory that is read, not
one that is written: an EEPROM whose writes went to the host, a processor
without RAM, a programming interface without its storing instructions.

With bit 26 of STREAM_RX (WRITES) set beside LOOK, a word the machine
pushes with its own bit 26 set is no question. Its bits 15..0 are written
to the store at the address in bits 25..16, and nothing comes back. A word
with bit 26 clear is looked up as before. No instruction is added, and for
the host it is still what it could have done itself: read RXF, write
STORE_PTR, write STORE_DATA. (docs/registers.md, "The store"; the Verilog
is compared with this model on every clock by `store_written_at_addresses`
in verif/lockstep.)

The last tests are a memory at the pins: `sw/examples/store_ram.pio`, 16
words of 4 bits, read and written by a model of whoever owns the bus,
written here from the timing the program's header states."""
import pathlib
import random

import pytest

from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.store import (STREAM_BYTES_LSB, STREAM_LOOK_LSB, STREAM_RX, STREAM_WRITES_LSB, MimicStore, StoreBus,
                         StoreHost)

ROOT = pathlib.Path(__file__).resolve().parents[2]
LOOK, BYTES, WRITES, RUN = 1 << STREAM_LOOK_LSB, 1 << STREAM_BYTES_LSB, 1 << STREAM_WRITES_LSB, 1 << 31
WRITE = 1 << R.LOOK_WRITE_LSB            # in a pushed word
WRITE_CLOCKS = 2             # from the clock of the `push` to the clock at whose end the store holds the word
ANSWER_CLOCKS = 4            # as for any look-up (test_store_lookup.py)


def word(addr, data):
    return WRITE | addr << 16 | data


# Push whatever the host puts into the TX queue. (Only for words that are
# writes: an answer would come back into the same queue and be pushed on.)
RELAY = assemble_one("""
.program relay
.wrap_target
    pull block
    mov isr, osr
    push block
.wrap
""")

# Push one word of the host's and stop.
ONCE = assemble_one("""
.program once
    pull block
    mov isr, osr
    push block
halt:
    jmp halt
""")

# Write one word, then ask for it, and show the answer.
WRITE_AND_ASK = assemble_one("""
.program write_and_ask
    set x, 1
    in x, 1             ; bit 26: a write
    set x, 21
    in x, 10            ; at address 21
    set x, 19
    in x, 16            ; the word 19
    push block
    set x, 21
    mov isr, x
    push block          ; and the question: what is at 21?
    pull block
    mov pins, osr
halt:
    jmp halt
""")


class Desk:
    def __init__(self, pads=None, **store):
        self.model = MimicStore(**store)
        self.out, self.oe, self.pcs, self.mem21 = [], [], [], []
        self.bus = StoreBus(self.model, pads or (lambda: 0), self._trace)
        self.host = StoreHost(self.bus, 4)

    def _trace(self, cycle, out, oe):
        self.out.append(out)
        self.oe.append(oe)
        self.pcs.append(tuple(s.pc for s in self.model.sm))
        self.mem21.append(self.model.mem[21])

    def run(self, n):
        self.bus.idle(n)


def relaying(d, sm=0, mode=RUN | LOOK | WRITES, prog=RELAY):
    h = d.host
    h.load_program(prog, sm)
    c = SMConfig.for_program(prog)
    c.set_out_shift(True, False, 32).set_in_shift(False, False, 32)
    h.sm_init(sm, c)
    d.bus.write(STREAM_RX, mode | sm << 28)
    h.set_enabled(1 << sm)


@pytest.mark.parametrize("sm", (0, 1, 2, 3))
def test_a_program_writes_the_word_it_names(sm):
    d, rnd = Desk(), random.Random(1 + sm)
    before = [rnd.getrandbits(16) for _ in range(1024)]
    d.host.store_write(0, before)
    relaying(d, sm=sm)
    want = list(before)
    for _ in range(300):
        addr, data = rnd.randrange(1024), rnd.getrandbits(16)
        d.host.put(sm, word(addr, data))
        want[addr] = data
        d.run(rnd.randrange(12))
    d.run(20)
    assert d.host.store_read(0, 1024) == want
    assert want != before


def test_the_word_is_in_the_store_two_clocks_after_the_push():
    """Part of what is proposed: the store takes the word from the RX queue
    in the clock after the push and writes the memory in the next."""
    d = Desk()
    d.host.load_program(WRITE_AND_ASK, 0)
    c = SMConfig.for_program(WRITE_AND_ASK)
    c.set_out_pins(0, 16).set_out_shift(True, False, 32).set_in_shift(False, False, 32)
    d.host.sm_init(0, c)
    d.host.sm_set_pindirs(0, 0, 0xFFFF)
    d.host.look_up(0, writes=True)
    d.host.set_enabled(1)
    d.run(60)
    pcs = [p[0] for p in d.pcs]
    push = next(i for i in range(1, len(pcs)) if pcs[i - 1] == 6 and pcs[i] == 7)      # the clock of the first push
    stored = next(i for i, v in enumerate(d.mem21) if v == 19)                         # the first clock that ends with it
    assert stored - push == WRITE_CLOCKS
    # ... and the question pushed three instructions later is answered with the new word, in the usual four clocks
    assert d.out[-1] == 19
    ask = next(i for i in range(1, len(pcs)) if pcs[i - 1] == 9 and pcs[i] == 10)
    leave = next(i for i in range(1, len(pcs)) if pcs[i - 1] == 10 and pcs[i] == 11)
    assert leave - ask == ANSWER_CLOCKS


def test_a_question_straight_after_a_write_sees_the_new_word():
    """The store takes one pushed word at a time, in order. A write and a
    question for the same address pushed in two clocks running: the answer
    is the word just written."""
    prog = assemble_one("""
    .program back_to_back
        pull block
        mov isr, osr
        pull block
        push block          ; the write
        mov isr, osr
        push block          ; the question, in the next clock but one
        pull block
        mov pins, osr
    halt:
        jmp halt
    """)
    rnd = random.Random(3)
    for _ in range(20):
        d = Desk()
        addr, old, new = rnd.randrange(1024), rnd.getrandbits(16), rnd.getrandbits(16)
        d.host.store_write(addr, [old])
        d.host.load_program(prog, 0)
        c = SMConfig.for_program(prog)
        c.set_out_pins(0, 16).set_out_shift(True, False, 32).set_in_shift(False, False, 32)
        d.host.sm_init(0, c)
        d.host.sm_set_pindirs(0, 0, 0xFFFF)
        d.host.look_up(0, writes=True)
        d.host.put(0, word(addr, new))
        d.host.put(0, addr)
        d.host.set_enabled(1)
        d.run(40)
        assert d.out[-1] == new
        assert d.host.store_read(addr, 1) == [new]


def test_a_word_without_the_bit_is_still_a_question():
    d = Desk()
    words = list(range(500, 1524))
    d.host.store_write(0, words)
    relaying(d, prog=ONCE)
    d.host.put(0, 7 | 0x1234 << 11 & ~WRITE)     # bit 26 clear, other high bits set: only the address counts
    d.run(12)
    assert d.host.tx_level(0) == 1                # the answer is waiting
    assert d.host.store_read(0, 1024) == words


@pytest.mark.parametrize("mode", (RUN | LOOK, RUN | LOOK | BYTES | WRITES, RUN | WRITES))
def test_the_bit_needs_the_look_up_and_whole_words(mode):
    """WRITES counts only beside LOOK and without BYTES. In every other
    setting the register reads back without it and no pushed word is
    written at an address: with LOOK it is looked up, bit 26 or not, and
    without LOOK it is a word of an ordinary stream into the store."""
    d, rnd = Desk(), random.Random(4)
    words = [rnd.getrandbits(16) for _ in range(1024)]
    d.host.store_write(0, words)
    relaying(d, mode=mode | 100 | 100 << 16, prog=ONCE)  # (as a stream it has nothing to move)
    assert not d.bus.read(STREAM_RX) & WRITES
    d.host.put(0, word(300, 0xBEEF))
    d.run(12)
    assert d.host.store_read(0, 1024) == words


def test_the_word_s_layout_does_not_follow_hostrx_top():
    """EXTCTRL.HOSTRX_TOP says which half of a pushed word a look-up (and
    an ordinary stream) takes: the top half if set. A write is laid out
    the same either way: data in bits 15..0, address in 25..16. With the
    bit set a question's address is in bits 25..16 as well."""
    d = Desk()
    d.host.store_write(0, list(range(1024)))
    h = d.host
    h.load_program(ONCE, 0)
    c = SMConfig.for_program(ONCE)
    c.set_out_shift(True, False, 32).set_in_shift(False, False, 32).set_host_width(32, rx_top=True)
    h.sm_init(0, c)
    h.look_up(0, writes=True)
    h.set_enabled(1)
    h.put(0, word(40, 0xABCD) | 0xF800 << 16)        # (the bits above bit 26 do not count)
    d.run(10)
    assert h.store_read(39, 3) == [39, 0xABCD, 41]
    h.set_enabled(0)
    h.sm_exec(0, 0x0000)                             # jmp 0: once more
    h.set_enabled(1)
    h.put(0, 40 << 16 | 0x0007)                      # a question: the address is in the top half, the bottom is not looked at
    d.run(10)
    assert h.tx_level(0) == 1 and d.model.fifo[0].tx[0] == 0xABCDABCD
    assert h.store_read(0, 1024) == list(range(40)) + [0xABCD] + list(range(41, 1024))


def test_the_host_reads_what_a_program_just_wrote():
    """The store reads the word at STORE_PTR ahead for the host. A program
    then writes that address. The host's next read gives the new word:
    the store reads ahead again when a machine writes where the pointer
    is. (A review found the old word coming back; test/test_store_chip.py
    has the case through the pins.) The same for an ordinary stream into
    the store."""
    d = Desk()
    d.host.store_write(40, [111, 222, 333])
    relaying(d, prog=ONCE)
    d.bus.write(R.STORE_PTR, 41)
    d.run(3)                                         # 222 is read ahead
    d.host.put(0, word(41, 0xBEEF))
    d.run(8)
    assert d.bus.read(R.STORE_DATA) == 0xBEEF
    assert d.bus.read(R.STORE_DATA) == 333           # and the pointer went on as always

    d = Desk()
    d.host.store_write(40, [111, 222, 333])
    relaying(d, mode=RUN | 41 | 42 << 16, prog=ONCE)        # a stream of one word into address 41
    d.bus.write(R.STORE_PTR, 41)
    d.run(3)
    d.host.put(0, 0x00001234)
    d.run(8)
    assert d.bus.read(R.STORE_DATA) == 0x1234


def test_the_register_reads_back():
    d = Desk()
    relaying(d, sm=2)
    assert d.bus.read(STREAM_RX) == RUN | LOOK | WRITES | 2 << 28
    d.host.put(2, word(777, 5))
    d.run(10)
    assert d.bus.read(STREAM_RX) == RUN | LOOK | WRITES | 2 << 28 | 777          # the address of the last write
    d.bus.write(STREAM_RX, 0)
    assert d.bus.read(STREAM_RX) == 0


def test_the_chip_before_it_writes_nothing():
    """The control: the same run on the chip without WRITES."""
    d, rnd = Desk(writes=False), random.Random(5)
    words = [rnd.getrandbits(16) for _ in range(1024)]
    d.host.store_write(0, words)
    relaying(d, prog=ONCE)
    assert not d.bus.read(STREAM_RX) & WRITES
    d.host.put(0, word(300, 0xBEEF))
    d.run(12)
    assert d.host.tx_level(0) == 1                # it was looked up
    assert d.host.store_read(0, 1024) == words


def test_the_host_and_the_program_write_side_by_side():
    """The memory does one thing a clock and the host goes first. A program
    writes the lower half while the host writes the upper half as fast as
    it can: every word of both arrives."""
    d, rnd = Desk(), random.Random(6)
    relaying(d)
    want = [0] * 1024
    waited = 0
    for k in range(400):
        addr, data = rnd.randrange(512), rnd.getrandbits(16)
        d.host.put(0, word(addr, data))
        want[addr] = data
        base = 512 + rnd.randrange(500)
        mine = [rnd.getrandbits(16) for _ in range(rnd.randrange(1, 6))]
        d.bus.write(R.STORE_PTR, base)
        for w in mine:
            waited += d.model.rx.wr                      # the program's write is in hand and the host is at the port
            d.bus.write(R.STORE_DATA, w)
        want[base:base + len(mine)] = mine
    d.run(20)
    assert d.host.store_read(0, 1024) == want
    assert waited > 20


# ------------------------------------------------------------ a memory at the pins
RAM = assemble_one((ROOT / "sw" / "examples" / "store_ram.pio").read_text())
WE, STROBE = 14, 15
READ_CLOCKS = 14             # from the strobe at the pad to the data on the pads
RELEASE_CLOCKS = 4           # from the strobe's fall to the pads released
WRITE_DONE_CLOCKS = 15       # from the strobe at the pad to the word in the store
WRITE_HOLD_CLOCKS = 4        # how long a write's address, data and strobe must stay


class Owner:
    """Whoever owns the bus of a 16-word memory of 4 bits: it puts the
    address, the write enable and (for a write) the data on the pads, raises
    the strobe a clock later, holds it, and lowers it. For a read it takes
    the data pads `READ_CLOCKS` after the strobe, and reports which pads
    the chip drove then and which `RELEASE_CLOCKS` after the strobe fell."""

    def __init__(self, **store):
        self.pads = 0
        self.d = Desk(pads=lambda: self.pads, **store)
        h = self.d.host
        h.load_program(RAM, 1)
        c = SMConfig.for_program(RAM)
        c.set_in_pins(0).set_out_pins(0, 4).set_set_pins(0, 4).set_jmp_pin(WE)
        c.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        h.sm_init(1, c)
        h.look_up(1, writes=True)
        h.set_enabled(1 << 1)
        self.d.run(4)

    def write(self, addr, data, hold=WRITE_HOLD_CLOCKS):
        self.pads = data | addr << 4 | 1 << WE
        self.d.run(1)
        self.pads |= 1 << STROBE
        self.d.run(hold)
        self.pads = 0
        self.d.run(WRITE_DONE_CLOCKS - hold + 1)

    def read(self, addr, hold=READ_CLOCKS):
        self.pads = addr << 4
        self.d.run(1)
        self.pads |= 1 << STROBE
        self.d.run(hold)
        data, driven = self.d.out[-1] & 15, self.d.oe[-1] & 0xFF
        self.pads = 0
        self.d.run(RELEASE_CLOCKS)
        return data, driven, self.d.oe[-1] & 0xFF


def test_a_memory_that_is_read_and_written_at_the_pins():
    o, rnd = Owner(), random.Random(7)
    ram = {a: 0 for a in range(16)}
    reads = 0
    for _ in range(400):
        addr = rnd.randrange(16)
        if rnd.random() < 0.5:
            data = rnd.randrange(16)
            o.write(addr, data)
            ram[addr] = data
        else:
            data, driven, after = o.read(addr)
            assert (data, driven, after) == (ram[addr], 0x0F, 0), f"address {addr}"
            reads += 1
    assert reads > 150 and len(set(ram.values())) > 8
    assert o.d.host.store_read(0, 16) == [ram[a] for a in range(16)]      # and the host finds the same words
    assert not any(o.d.host.store_read(16, 1008))                         # nothing written anywhere else


def test_the_times_the_example_states():
    """A read is on the pads 14 clocks after the strobe and not 13, and
    leaves them 4 clocks after the strobe falls and not 3; a write is in
    the store 15 clocks after the strobe; and a write whose address, data
    and strobe stay for 3 clocks is lost, for 4 it is not. (Two clocks of
    each are the pads' synchronisers.)"""
    o = Owner()
    o.write(9, 6)
    assert o.read(9, hold=READ_CLOCKS) == (6, 0x0F, 0)
    assert o.read(9, hold=READ_CLOCKS - 1)[1] == 0                        # not driven yet
    o.d.run(20)
    o.pads = 9 << 4 | 1 << STROBE
    o.d.run(READ_CLOCKS)
    o.pads = 0
    o.d.run(RELEASE_CLOCKS - 1)
    assert o.d.oe[-1] & 0xFF == 0x0F                                      # still driven
    o.d.run(1)
    assert o.d.oe[-1] & 0xFF == 0
    o = Owner()
    o.pads = 3 | 5 << 4 | 1 << WE
    o.d.run(1)
    o.pads |= 1 << STROBE
    o.d.run(WRITE_DONE_CLOCKS - 1)
    assert o.d.model.mem[5] == 0
    o.d.run(1)
    assert o.d.model.mem[5] == 3
    o = Owner()
    o.write(5, 3, hold=WRITE_HOLD_CLOCKS - 1)
    assert o.d.model.mem[5] == 0
    o.write(5, 3, hold=WRITE_HOLD_CLOCKS)
    assert o.d.model.mem[5] == 3


def test_the_example_on_the_chip_before_it_cannot_be_written():
    o = Owner(writes=False)
    o.write(9, 6)
    assert o.d.host.store_read(0, 16) == [0] * 16


# ------------------------------------------------------------ the store alone, clock by clock
def test_the_store_s_vectors_on_the_model_and_on_the_verilog():
    """verif/store_edges.py: one set of vectors for the store by itself,
    run on the model and, where Icarus Verilog is installed, on
    src/mimic_store.v."""
    import importlib.util
    import shutil
    spec = importlib.util.spec_from_file_location("store_edges", ROOT / "verif" / "store_edges.py")
    edges = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(edges)
    assert not edges.model()
    if shutil.which("iverilog"):
        import os
        here = os.getcwd()
        os.chdir(ROOT)
        try:
            assert edges.rtl() == 0
        finally:
            os.chdir(here)
