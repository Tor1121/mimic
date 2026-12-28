"""The store (sw/mimic/store.py, docs/store-study.md): a study, not in the
chip. What it does, and how many clocks it takes to do it."""
import pathlib
import random

import pytest

from mimic import regs as R
from mimic.asm import assemble, assemble_one
from mimic.host import Host, ModelBus, SMConfig
from mimic.model import Mimic
from mimic.store import (EXTCTRL_PAGES_LSB, PAGE_LOAD, STORE_DATA, STORE_PTR, STREAM_RX, STREAM_TX, MimicStore,
                         StoreBus, StoreHost)

EXAMPLES = pathlib.Path(__file__).resolve().parents[1] / "examples"
BLINK = assemble_one(".program blink\n set pindirs, 1\n.wrap_target\n set pins, 1\n set pins, 0\n.wrap\n")
FIRST = assemble_one(".program first\n set x, 2\nagain:\n mov pins, !null\n mov pins, null\n jmp x-- again\n set pins, 5\n")
SECOND = assemble_one(".program second\n.wrap_target\n mov pins, !null [2]\n mov pins, null [2]\n.wrap\n")
PAGE_CLOCKS = 100        # from the instruction that names a page to the first instruction of that page


class Desk:
    def __init__(self, store=True):
        self.model = MimicStore() if store else Mimic()
        self.pads_in, self.out, self.oe, self.pcs = 0, [], [], []
        self.pads = lambda: self.pads_in
        self.bus = (StoreBus if store else ModelBus)(self.model, lambda: self.pads(), self._trace)
        self.host = (StoreHost if store else Host)(self.bus, 4)

    def _trace(self, cycle, out, oe):
        self.out.append(out)
        self.oe.append(oe)
        self.pcs.append(tuple(s.pc for s in self.model.sm))

    def run(self, n):
        self.bus.idle(n)

    def pin(self, n, since=0):
        return [(v >> n) & 1 for v in self.out[since:]]


def paged(d, sm=0, pin=8, pages=True):
    """FIRST on a machine with the page pins switched on, SECOND in page 5."""
    h = d.host
    h.load_program(FIRST, sm)
    c = SMConfig.for_program(FIRST)
    c.set_out_pins(pin, 1).set_set_pins(27, 5).set_wrap(0, 31)
    c._field("extctrl", EXTCTRL_PAGES_LSB, 1, int(pages))
    h.sm_init(sm, c)
    h.store_page(5, SECOND)


def test_the_host_reads_back_what_it_wrote_and_the_address_wraps():
    d, rnd = Desk(), random.Random(1)
    words = [rnd.getrandbits(16) for _ in range(1024)]
    d.host.store_write(0, words)
    assert d.host.store_read(0, 1024) == words
    assert d.host.store_read(1000, 40) == words[1000:] + words[:16]
    assert d.bus.read(STORE_PTR) == 16
    d.host.store_write(1023, [0xAAAA, 0x5555])                      # over the end
    assert d.host.store_read(1023, 2) == [0xAAAA, 0x5555] and d.host.store_read(1, 1) == [words[1]]


def test_a_program_goes_on_in_another_page_by_itself():
    d = Desk()
    paged(d)
    t0 = len(d.out)
    d.host.set_enabled(1)
    d.run(PAGE_CLOCKS + 40)
    pcs = [p[0] for p in d.pcs[t0:]]
    asked = pcs.index(5)                        # the clock in which `set pins, 5` ran (the instruction at 4)
    assert pcs[asked - 1] == 4
    began = next(k for k in range(asked + 2, len(pcs)) if pcs[k] == 1)       # the new page's first instruction ran
    assert began - asked == PAGE_CLOCKS
    assert d.model.swaps == 1 and d.model.core.imem[0][:3] == SECOND.instructions + [0]
    assert pcs[asked:began - 1] == [5] * (PAGE_CLOCKS - 1)           # held where it was until the jump
    wave = d.pin(8, t0)
    assert wave[began:began + 12] == [1, 1, 1, 0, 0, 0, 0, 1, 1, 1, 0, 0]  # SECOND, then the `jmp 0` the page is padded with
    assert 1 not in wave[asked + 1:began]                             # nothing moved during the swap
    assert d.host.page_busy() == 0


def test_the_other_machines_do_not_notice_a_swap():
    def run(swap):
        d = Desk()
        h = d.host
        h.load_program(BLINK, 1)
        c = SMConfig.for_program(BLINK)
        c.set_set_pins(10, 1).set_clkdiv(3.5)
        h.sm_init(1, c)
        paged(d, pages=swap)
        t0 = len(d.out)
        h.set_enabled(0b11)
        d.run(400)
        return d.pin(10, t0), d.model.swaps
    with_swap, without = run(True), run(False)
    assert with_swap[1] == 1 and without[1] == 0
    assert with_swap[0] == without[0] and with_swap[0].count(1) > 50


def test_the_host_swaps_a_page_and_keeps_its_own_place_in_the_program_memories():
    d = Desk()
    h = d.host
    h.load_program(BLINK, 0)
    c = SMConfig.for_program(BLINK)
    c.set_set_pins(8, 2)
    h.sm_init(0, c)
    h.store_page(3, SECOND)
    h.set_enabled(1)
    d.run(10)
    h.bus.write(R.IMEM_PTR, (0b1000 << R.IMEM_PTR_MASK_LSB) | 7)     # the host is about to load machine 3 from word 7
    h.page_load(0, 3)
    assert h.page_busy() == 1
    h.bus.write(R.IMEM_DATA, 0x1234)                                  # ... and does, while the swap is under way
    d.run(PAGE_CLOCKS + 20)
    assert h.page_busy() == 0 and d.model.swaps == 1
    assert d.model.core.imem[0][:2] == SECOND.instructions
    assert d.model.core.imem[3][7] == 0x1234 and d.model.core.imem[0][7] == 0
    assert d.bus.read(R.IMEM_PTR) == (0b1000 << R.IMEM_PTR_MASK_LSB) | 8
    assert d.bus.read(R.CTRL) & 15 == 1                               # the enable bit the host wrote is what it reads


def test_two_machines_ask_at_once_and_are_served_in_turn():
    d = Desk()
    paged(d, 0, 8)
    paged(d, 1, 9)
    t0 = len(d.out)
    d.host.set_enabled(0b11)
    d.run(2 * PAGE_CLOCKS + 60)
    assert d.model.swaps == 2
    for sm in (0, 1):
        assert d.model.core.imem[sm][:2] == SECOND.instructions
    began = [next(k for k in range(20, len(d.out) - t0) if d.pin(8 + sm, t0)[k]) for sm in (0, 1)]
    assert 90 < began[1] - began[0] < 110                             # the second waits for the first


def test_a_machine_asked_for_again_during_its_swap_stays_held_until_its_turn():
    """Found by the proof of the engine (verif/formal/store.sby), in model
    and Verilog alike: the host asks for a second page for machine 1 while
    machine 1 is being swapped, and machine 0 is waiting too. When the first
    swap ends the engine turns to machine 0, and machine 1 must not run in
    between: it would run the page it was not meant to stay in."""
    d = Desk()
    paged(d, 0, 8)
    paged(d, 1, 9)
    d.host.store_page(6, BLINK)
    d.host.set_enabled(0b10)                    # machine 1 alone: it asks for page 5
    d.run(30)
    assert d.model.pg_busy and d.model.pg_sm == 1
    d.host.page_load(1, 6)                      # the host wants page 6 for it after all ...
    d.host.page_load(0, 5)                      # ... and a page for machine 0, which is served first
    held = []
    for _ in range(3 * PAGE_CLOCKS + 30):
        d.run(1)
        held.append((d.model.hold >> 1) & 1)
        if d.model.swaps == 3:
            break
    assert d.model.swaps == 3 and 0 not in held[:-1]
    assert d.model.core.imem[1][:3] == BLINK.instructions and d.model.core.imem[0][:2] == SECOND.instructions
    assert d.host.page_busy() == 0


def test_a_stream_with_nothing_to_move_does_not_start():
    d = Desk()
    d.bus.write(STREAM_TX, 100 | (100 << 16) | (1 << 31))
    d.bus.write(STREAM_RX, 7 | (7 << 16) | (2 << 28) | (1 << 31))
    assert d.host.stream_left() == (0, False) and d.host.stream_left(rx=True) == (0, False)


def test_without_the_bit_the_page_pins_are_not_there():
    d = Desk()
    paged(d)
    d.host.bus.write(R.sm_reg(0, R.SM_EXTCTRL), 0)
    d.host.set_enabled(1)
    d.run(300)
    assert d.model.swaps == 0 and d.model.core.imem[0][:len(FIRST.instructions)] == FIRST.instructions


def test_a_uart_sends_forty_bytes_out_of_the_store():
    d = Desk()
    h = d.host
    tx = assemble_one((EXAMPLES / "uart_tx.pio").read_text())
    h.load_program(tx, 1)
    c = SMConfig.for_program(tx)
    c.set_out_shift(True, False, 32)
    c.set_out_pins(12, 1).set_sideset_pins(12)
    c.set_clkdiv(1)
    h.sm_init(1, c)
    h.set_enabled(0b10)
    d.run(20)
    text = bytes(range(65, 105))
    h.store_write(200, list(text))
    t0 = len(d.out)
    h.stream_tx(1, 200, len(text))
    assert h.stream_left() == (len(text), True)
    d.run(len(text) * 80 + 100)
    line, got, i = d.pin(12, t0), [], 1
    while i < len(line) - 80:
        if line[i - 1] == 1 and line[i] == 0:
            got.append(sum(line[i + 4 + 8 * (k + 1)] << k for k in range(8)))
            i += 76
        else:
            i += 1
    assert bytes(got) == text
    assert h.stream_left() == (0, False)
    assert not h.bus.read(R.FDEBUG) >> R.FDEBUG_TXOVER_LSB & 15       # the engine never wrote a full queue


def test_an_ethernet_frame_of_full_size_goes_out_of_the_store_from_one_machine():
    """The chip in `main` sends frames of up to 144 bytes and needs all four
    machines for it (three pass words along). The same program, unchanged,
    on one machine with the store behind it: the longest frame there is,
    1,514 bytes and the CRC the chip adds. It takes its words 16 bits at a
    time, which is one setting."""
    import zlib

    import test_ethernet as te
    d = Desk()
    h = d.host
    p = assemble((EXAMPLES / "ethernet_tx.pio").read_text())["ethernet_tx"]
    h.load_program(p, 2)
    c = SMConfig.for_program(p)
    c.set_out_pins(te.TD, 2).set_set_pins(te.TD, 2).set_sideset_pins(R.VPIN_CRC_LSB)
    c.set_out_shift(True, True, 16).set_clkdiv_int_frac(1)
    c.set_coder().set_crc()
    h.sm_init(2, c)
    for which in (0, 1):
        h.crc_config(which, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True, send_inverted=True)
    h.coder_config(nrzi=False, stuff=0, idle=0, manchester=True)
    h.set_enabled(0b0100)
    frame = te.frame_of(1514)
    words = [62, len(frame) * 8 - 2, 0x5555, 0x5555, 0x5555, 0xD555]
    words += [int.from_bytes(frame[i:i + 2], "little") for i in range(0, len(frame), 2)]
    assert len(words) == 763                                          # about three quarters of one store half
    h.store_write(0, words)
    h.stream_tx(2, 0, len(words))
    d.run(30)
    t0 = len(d.out)
    h.bus.write(R.IRQ_FORCE, 1 << 4)                                  # go
    d.run(2 * (64 + 8 * len(frame) + 32) + 400)
    wave = [((o >> te.TD) & 1, (o >> (te.TD + 1)) & 1, (e >> te.TD) & 3 == 3) for o, e in zip(d.out[t0:], d.oe[t0:])]
    got = te.as_bytes(te.decode(wave))
    assert got[:8] == bytes([0x55] * 7 + [0xD5])
    assert got[8:-4] == frame
    assert got[-4:] == zlib.crc32(frame).to_bytes(4, "little")
    assert h.stream_left() == (0, False)
    assert d.model.core.sm_enable == 0b0100                           # one machine did it; the other three were never started


def test_a_capture_of_every_clock_goes_into_the_store():
    d = Desk()
    h = d.host
    cap = assemble_one(".program cap\n in pins, 16\n")
    h.load_program(cap, 2)
    c = SMConfig.for_program(cap)
    c.set_in_pins(0).set_in_shift(False, True, 16).set_wrap(0, 0)
    c.set_clkdiv(1)
    h.sm_init(2, c)
    seen = []

    def pads():
        seen.append((len(seen) * 2654435761 >> 7) & 0xFFFF)
        return seen[-1]
    d.pads = pads
    h.stream_rx(2, 100, 300)
    t0 = len(seen)
    h.set_enabled(0b100)
    d.run(310)
    assert h.stream_left(rx=True) == (0, False)
    got = h.store_read(100, 300)
    assert got[1:] == seen[t0:t0 + 299]                               # a sample a clock, none lost
    assert h.store_read(99, 1) == [0] and h.store_read(400, 1) == [0]  # and nothing outside its addresses


def test_the_host_goes_first_and_the_engine_waits():
    """A host access in every other clock: the swap takes longer and ends
    the same. With one in every clock it would wait for ever, and SPI cannot
    do that: its accesses are sixteen clocks apart."""
    d = Desk()
    paged(d)
    d.host.set_enabled(1)
    for k in range(3 * PAGE_CLOCKS):
        d.bus.read(R.FSTAT)
        d.run(1)
        if d.model.swaps:
            break
    assert PAGE_CLOCKS / 2 < k < 1.6 * PAGE_CLOCKS
    assert d.model.swaps == 1 and d.model.core.imem[0][:2] == SECOND.instructions


@pytest.mark.parametrize("seed", range(4))
def test_a_chip_whose_store_is_left_alone_is_the_chip(seed):
    """The same random bus accesses and pads on the model and on the model
    with the store around it: the same reads and the same pads, clock by clock."""
    rnd = random.Random(seed)
    a, b = Desk(store=False), Desk(store=True)
    for d in (a, b):
        d.host.load_program(BLINK, 0)
        c = SMConfig.for_program(BLINK)
        c.set_set_pins(8, 3)
        d.host.sm_init(0, c)
        d.host.set_enabled(1)
    for _ in range(3000):
        pads = rnd.getrandbits(16)
        k = rnd.random()
        addr = rnd.choice([x for x in range(0x60) if not STORE_PTR <= x <= STREAM_RX])
        bus = None if k < 0.6 else ("r", addr) if k < 0.8 else ("w", addr, rnd.getrandbits(32) & ~(1 << EXTCTRL_PAGES_LSB))
        ra, rb = a.model.step(pads, bus), b.model.step(pads, bus)
        assert ra == rb and a.model.pads_out == b.model.pads_out and a.model.pads_oe == b.model.pads_oe
    assert a.model.snapshot() == b.model.core.snapshot()
    assert STORE_DATA == 0x1C and PAGE_LOAD == 0x1D and STREAM_TX == 0x1E
