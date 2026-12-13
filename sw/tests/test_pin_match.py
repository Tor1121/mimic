"""PIN_MATCH and pin 26: a program can wait for, or jump on, a combination
of pads.

A PIO program can look at one pin at a time with `wait` and `jmp pin`.
PIN_MATCH names some pads and a level for each; pin 26 then reads 1 when
every one of them had its level, a clock ago. Both rounds of the held-out
test met protocols that wanted this (docs/held-out-2.md)."""
import random

import pytest

from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from util import Bench, example

PIN = R.VPIN_MATCH


def bench():
    pads = [0]
    b = Bench(pads=lambda: pads[0])
    return b, pads


def pin26(b):
    """Pin 26 as the machines see it in the clock this read takes."""
    return (b.bus.read(R.PINS) >> PIN) & 1


def test_the_register_reads_back_and_starts_at_nothing():
    b, pads = bench()
    assert b.bus.read(R.PIN_MATCH) == 0
    pads[0] = 0xFFFF
    assert [pin26(b) for _ in range(6)] == [0] * 6          # no pad counts: 0, whatever the pads do
    b.bus.write(R.PIN_MATCH, 0x8001_8001)
    b.run(4)
    assert b.bus.read(R.PIN_MATCH) == 0x8001_8001
    b.host.pin_match({3: 1, 5: 0, 15: 1})
    b.run(4)
    assert b.bus.read(R.PIN_MATCH) == (0b1000_0000_0010_1000 << 16) | 0b1000_0000_0000_1000
    b.host.pin_match()
    b.run(4)
    assert b.bus.read(R.PIN_MATCH) == 0
    with pytest.raises(ValueError):
        b.host.pin_match({16: 1})


@pytest.mark.parametrize("bypass", [0, 0xFFFF])
def test_it_is_the_comparison_one_clock_late(bypass):
    """On every clock pin 26 is: (the 16 pads as the machines saw them in
    the clock before, taken where the mask has a 1) equal to (the levels,
    taken likewise), and the mask not empty. "As the machines saw them"
    is pins 0 to 15 of the same register, so the pad's own way in (two
    clocks through the synchroniser, none with the bypass) is in both."""
    rng = random.Random(26)
    b, pads = bench()
    b.bus.write(R.INPUT_SYNC_BYPASS, bypass)
    b.run(4)
    for _ in range(12):
        mask = rng.choice([1 << rng.randrange(16), rng.getrandbits(16) & rng.getrandbits(16), 0x0030])
        levels = rng.getrandbits(16)
        b.bus.write(R.PIN_MATCH, (mask << 16) | levels)
        b.run(4)
        seen = b.bus.read(R.PINS)
        hits = 0
        for _ in range(60):
            # pads that agree with the levels where it matters, with one of those turned
            # over one time in three, so that the match comes and goes
            counting = [k for k in range(16) if mask >> k & 1]
            wrong = 1 << rng.choice(counting) if counting and rng.random() < 1 / 3 else 0
            pads[0] = (levels & mask | rng.getrandbits(16) & ~mask) ^ wrong
            now = b.bus.read(R.PINS)
            want = int(mask != 0 and (seen ^ levels) & mask == 0)
            assert (now >> PIN) & 1 == want
            hits += want
            seen = now
        assert mask == 0 or 0 < hits < 60


def test_every_pad_counts_alone_and_with_all_the_others():
    """Each of the 16 pads on its own, at either level; and all 16
    together, where one pad wrong is enough. (A comparison that left one
    pad out would pass the random test above most of the time.)"""
    b, pads = bench()
    b.bus.write(R.INPUT_SYNC_BYPASS, 0xFFFF)
    for pad in range(16):
        for level in (0, 1):
            b.host.pin_match({pad: level})
            for others in (0, 0xFFFF & ~(1 << pad)):
                pads[0] = others | (level << pad)
                b.run(6)
                assert pin26(b) == 1, (pad, level)
                pads[0] = others | ((1 - level) << pad)
                b.run(6)
                assert pin26(b) == 0, (pad, level)
    for levels in (0xA5C3, 0x5A3C):
        b.host.pin_match({pad: (levels >> pad) & 1 for pad in range(16)})
        pads[0] = levels
        b.run(6)
        assert pin26(b) == 1
        for pad in range(16):
            pads[0] = levels ^ (1 << pad)
            b.run(4)
            assert pin26(b) == 0, pad
            pads[0] = levels
            b.run(4)
            assert pin26(b) == 1


def test_how_late_from_the_pad():
    """From a pad to pin 26: three clocks through the synchroniser, one
    with the bypass (the comparison's own flip-flop)."""
    for bypass, late in ((0, 3), (0xFFFF, 1)):
        b, pads = bench()
        b.bus.write(R.INPUT_SYNC_BYPASS, bypass)
        b.host.pin_match({2: 1, 9: 0})
        b.run(6)
        assert pin26(b) == 0
        pads[0] = 0b100                      # from the next clock on, the pads match
        got = [pin26(b) for _ in range(6)]
        assert got.index(1) == late and got[late:] == [1] * (6 - late), (bypass, got)
        pads[0] = 0b1000000100               # pad 9 goes high: no match
        got = [pin26(b) for _ in range(6)]
        assert got.index(0) == late and got[late:] == [0] * (6 - late), (bypass, got)


def test_the_inversion_of_inputs_comes_first():
    """PAD_IN_INV turns a pad over before anything sees it, the comparison
    included."""
    b, pads = bench()
    b.bus.write(R.PAD_IN_INV, 1 << 4)
    b.host.pin_match({4: 1})
    b.run(6)
    pads[0] = 0
    b.run(4)
    assert pin26(b) == 1
    pads[0] = 1 << 4
    b.run(4)
    assert pin26(b) == 0


def test_a_program_answers_to_an_address():
    """A bus of four address lines (pads 4 to 7) and a strobe (pad 3, low
    when the address is good). The machine drives pad 0 high for as long
    as its address, 0b1011, is being strobed. With one pin to look at, a
    PIO program would need five waits in a row and would still answer to
    lines that were right one after another, not together."""
    b, pads = bench()
    prog = example("address_match")
    b.host.load_program(prog, 0)
    c = SMConfig.for_program(prog)
    c.set_in_pins(PIN).set_set_pins(0, 1)
    b.host.sm_init(0, c)
    b.host.sm_set_pindirs(0, 1, 1)
    b.host.pin_match({7: 1, 6: 0, 5: 1, 4: 1, 3: 0})
    b.host.set_enabled(1)
    b.run(8)

    def bus(address, strobe_low):
        pads[0] = (address << 4) | (0 if strobe_low else 1 << 3)
        b.run(12)
        return b.model.pads_out & 1

    assert bus(0b1011, False) == 0                      # the address without the strobe
    assert bus(0b1011, True) == 1
    assert bus(0b1011, False) == 0
    for other in range(16):
        assert bus(other, True) == (1 if other == 0b1011 else 0), other
        bus(other, False)
    # lines that are right one after another, never together: no answer
    for address in (0b1000, 0b0011, 0b1010, 0b0001):
        assert bus(address, True) == 0
    # how soon: five clocks from the pads to the answer on the pad
    bus(0, False)
    pads[0] = 0b1011 << 4
    seen = []
    for _ in range(8):
        b.run(1)
        seen.append(b.model.pads_out & 1)
    assert seen.index(1) == 4, seen


JUMPS = """
.program jumps
.wrap_target
    jmp pin yes
    set pins, 0
    jmp done
yes:
    set pins, 1
done:
    nop
.wrap
"""


def test_jmp_pin_takes_it_and_the_chips_own_pads_count():
    """`jmp pin` with pin 26 as the jump pin. And in loopback the pads read
    what the chip drives, so one machine can act on what two others are
    doing at once."""
    b, pads = bench()
    prog = assemble_one(JUMPS)
    b.host.load_program(prog, 0)
    c = SMConfig.for_program(prog)
    c.set_jmp_pin(PIN).set_set_pins(0, 1)
    b.host.sm_init(0, c)
    b.host.sm_set_pindirs(0, 1, 1)
    b.host.pin_match({8: 1, 9: 1})
    b.host.set_enabled(1)
    for want, value in ((0, 0), (0, 1 << 8), (1, 3 << 8), (0, 2 << 8), (1, 3 << 8)):
        pads[0] = value
        b.run(16)
        assert b.model.pads_out & 1 == want, value
    # loopback: pads 12 and 13 driven by the host through two other machines' pins
    b.bus.write(R.SYSCFG, 1)
    b.host.pin_match({12: 1, 13: 0})
    for want, levels in ((0, 0b00), (1, 0b01), (0, 0b11), (0, 0b10), (1, 0b01)):
        b.host.sm_set_pins(1, levels << 12, 3 << 12)
        b.run(16)
        assert b.model.pads_out & 1 == want, levels


def test_clearing_the_chip_clears_it():
    b, pads = bench()
    b.host.pin_match({0: 0})
    b.run(6)
    assert pin26(b) == 1
    b.host.clear()
    b.run(6)
    assert b.bus.read(R.PIN_MATCH) == 0 and pin26(b) == 0
