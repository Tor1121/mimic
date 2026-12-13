"""A write of the host's is not lost while a machine swaps pages.

The fault this file is for was found by a review of another branch
(docs/ai-usage-log.md, December 12), and it had been in the chip since the
store went in. A page swap writes 32 words to a machine's program memory
through the core's write sequencer, one every three clocks. The host's
writes to the configuration registers and to the program memories go
through the same sequencer, and the sequencer refuses a write in the two
clocks after it has taken one. The rule had been written down with only
the host in mind ("SPI words are at least sixteen clocks apart"). With a
swap under way, two host writes in three met a busy sequencer and were
gone, with nothing to tell the host.

Now such a write waits, the engine stands back, and the store makes the
write again in the first clock the sequencer is free: two clocks later at
the most (docs/registers.md, "Sequenced writes"). The Verilog is compared
with this model on every clock (verif/lockstep), and
`host_writes_while_a_machine_swaps_pages` in test/test_store_chip.py does
it through the pins."""
import random

import pytest

from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim
from mimic.store import PAGE_LOAD, MimicStore, StoreBus, StoreHost

RELOAD = assemble_one(".program reload\n set pins, 0\n")          # asks for page 0 again, for ever
OTHER = assemble_one(".program other\n" + "".join(" set pins, %d\n" % (k % 32) for k in range(20)))
CLKDIV2 = R.sm_reg(2, R.SM_CLKDIV)


class Desk:
    def __init__(self, **store):
        self.model = MimicStore(**store)
        self.bus = StoreBus(self.model)
        self.host = StoreHost(self.bus, 4)


def paging(host, on=True):
    """Machine 0 swaps to page 0 again and again: the sequencer is busy
    with a page word in two clocks of every three."""
    host.set_enabled(15, False)
    host.store_page(0, RELOAD)
    host.load_program(RELOAD, 0)
    c = SMConfig.for_program(RELOAD)
    c.set_set_pins(27, 5)
    c._field("extctrl", R.EXTCTRL_PAGES_LSB, 1, int(on))
    host.sm_init(0, c)
    host.set_enabled(1)


def writes_lost(bus, host, n=60, seed=1):
    rnd = random.Random(seed)
    lost = 0
    for i in range(1, n + 1):
        bus.idle(rnd.randrange(8))
        value = (i << 16) | (i << 8)
        bus.write(CLKDIV2, value)
        lost += bus.read(CLKDIV2) != value
    host.load_program(OTHER, 3)
    wrong = sum(a != b for a, b in zip(host.read_program(3, len(OTHER.instructions)), OTHER.instructions))
    return lost, wrong


@pytest.mark.parametrize("spi", (False, True))
def test_no_write_is_lost_while_a_machine_swaps_pages(spi):
    """60 writes of a configuration register and a program of 20 words for
    another machine, at the register bus and behind the SPI port."""
    if spi:
        sim = Sim(spi=True)
        bus, host, model = sim.bus, sim.host, sim.model
    else:
        d = Desk()
        bus, host, model = d.bus, d.host, d.model
    paging(host)
    before = model.swaps
    assert writes_lost(bus, host) == (0, 0)
    assert model.swaps - before >= 2                         # and the swaps went on meanwhile


def test_the_chip_before_it_lost_them():
    """The control: the same on the chip as it was. Behind the SPI port
    37 of the 60 register writes and all 20 words of the program are gone.
    (At the register bus the program survives: words written one after
    another, three clocks apart, leave the engine no clock to write in.)"""
    sim = Sim(spi=True, waits=False)
    paging(sim.host)
    assert writes_lost(sim.bus, sim.host) == (37, 20)
    d = Desk(waits=False)
    paging(d.host)
    assert writes_lost(d.bus, d.host)[0] > 15
    d = Desk(waits=False)
    paging(d.host, on=False)                                 # ... and nothing was lost without a swap under way
    assert writes_lost(d.bus, d.host) == (0, 0)


def test_a_write_at_every_clock_of_a_swap():
    """One swap asked for by the host, and one write of the register so
    many clocks after it, for every distance from 0 to 110 clocks. The
    register has the value two clocks after the write, as always, or one
    or two clocks later than that; and the swap ends at most three clocks
    later than it does undisturbed."""
    def one(after):
        d = Desk()
        d.host.store_page(5, RELOAD)
        d.host.load_program(RELOAD, 1)
        d.bus._step(("w", PAGE_LOAD, 5 | 1 << 8))
        start = d.model.cycle
        took = swap_end = None
        for k in range(160):
            if k == after:
                written = d.model.cycle
                d.bus._step(("w", CLKDIV2, 0x00070000))
            else:
                d.bus._step(None)
            if took is None and d.model.sm[2].clkdiv == 0x00070000:
                took = d.model.cycle - written
            if swap_end is None and d.model.swaps:
                swap_end = d.model.cycle - start
        return took, swap_end

    _, undisturbed = one(-1)
    assert undisturbed is not None
    seen = set()
    for after in range(0, 111):
        took, swap_end = one(after)
        seen.add(took)
        assert took in (2, 3, 4), f"written {after} clocks after the swap began: in the register {took} clocks later"
        assert undisturbed <= swap_end <= undisturbed + 3, (after, swap_end, undisturbed)
    assert seen == {2, 3, 4}                                 # no wait, one clock, two clocks


def test_a_new_access_takes_the_waiting_write_s_place():
    """At the register bus a host can do what the SPI port never does: a
    second access while its write waits. The second one counts, and the
    first is dropped."""
    def run(second):
        d = Desk()
        d.host.store_page(5, RELOAD)
        d.host.load_program(RELOAD, 1)
        d.bus._step(("w", PAGE_LOAD, 5 | 1 << 8))
        while "engine: page_word" not in d.model.did:
            d.bus._step(None)
        d.bus._step(("w", CLKDIV2, 0x00070000))              # the clock after a page word: the sequencer is busy
        assert d.model.wait == (CLKDIV2, 0x00070000)
        d.bus._step(second)
        for _ in range(8):
            d.bus._step(None)
        return d.model.sm[2].clkdiv, d.model.sm[3].clkdiv

    assert run(None) == (0x00070000, 0x00010000)
    assert run(("r", R.ID)) == (0x00010000, 0x00010000)                              # a read: the write is dropped
    assert run(("w", R.sm_reg(3, R.SM_CLKDIV), 0x00090000)) == (0x00010000, 0x00090000)   # another write: it waits in turn


def test_the_engine_stands_back_while_a_write_waits():
    d = Desk()
    paging(d.host)
    rnd = random.Random(3)
    waited = again = 0
    for _ in range(400):
        d.bus._step(("w", CLKDIV2, rnd.getrandbits(16) << 16) if rnd.random() < 0.15 else None)
        if "host write waits" in d.model.did or "host write still waits" in d.model.did:
            waited += 1
        if d.model.wait is not None:
            assert not any(x.startswith("engine:") for x in d.model.did) or "host write waits" in d.model.did
        again += "host write made again" in d.model.did
    assert waited > 20 and again > 10
