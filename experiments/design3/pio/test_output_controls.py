# SPDX-License-Identifier: Apache-2.0
"""Word-level PIO cases. Use only external requests, so every clock can replay."""
from itertools import product

import pytest

from mimic import isa, regs as R
from mimic.host import SMConfig
from mimic.sim import Sim


MODE = 0x6a
SPECIAL = 0xfe0000
STICKY = 1 << 17
INLINE = 1 << 18


def exec_addr(i):
    return R.sm_reg(i, R.SM_EXECCTRL)


def force(b, i, word):
    b.host.sm_exec(i, word)
    b.run(1)


def test_transparent_release_on_the_same_edge():
    """No driver shortcut. Both machines use ordinary PIO program words."""
    b = Sim()
    h = b.host
    b.bus.write(MODE, 1)
    # SM0 changes the level on every tick. SM1 runs a single OUT then
    # waits three clocks. Bit 1 of each 2-bit field controls transparency.
    h.load_program([0xe000, 0xe001], 0)
    h.load_program([0x6302, 0x6302, 0x6302, 0x20a0], 1)
    h.sm_init(0, SMConfig().set_set_pins(0, 1).set_wrap(0, 1))
    cfg = SMConfig().set_out_pins(0, 1)
    cfg.execctrl |= STICKY | INLINE | 1 << 19
    h.sm_init(1, cfg)
    h.put(1, 0b10_01_11)     # opaque one, transparent one, opaque zero
    force(b, 1, 0x80a0)
    h.enable_in_sync(3)
    b.run(16)
    assert b.out[-16:] == [1] * 4 + [0, 1, 0, 1] + [0] * 8
    assert b.oe[-16:] == [0] * 16
    assert b.model.sm[1].osr_cnt == 6
    assert b.model.sm[1].pc == 3


@pytest.mark.parametrize("spi", [False, True])
def test_enable_and_readback(spi):
    b = Sim(spi=spi)
    w, r = b.bus.write, b.bus.read
    assert r(MODE) == 0
    w(exec_addr(2), SPECIAL | R.EXECCTRL_RESET)
    assert r(exec_addr(2)) == R.EXECCTRL_RESET
    b.host.pio_compat(outputs=True)
    assert r(MODE) == 1
    assert r(exec_addr(2)) == R.EXECCTRL_RESET  # no resurrection
    for i in range(4):
        value = STICKY | INLINE | ((31 - i) << 19)
        w(exec_addr(i), R.EXECCTRL_RESET | value)
    for i in range(4):
        assert r(exec_addr(i)) == R.EXECCTRL_RESET | STICKY | INLINE | ((31 - i) << 19)
    w(MODE, 0)
    w(MODE, 1)
    for i in range(4):
        assert r(exec_addr(i)) == R.EXECCTRL_RESET
    b.host.clear()
    assert r(MODE) == 0
    assert r(R.DBG_PADOUT) == r(R.DBG_PADOE) == 0


def test_disabled_selectors_leave_every_program_word_alone():
    b = Sim()
    cfg = SMConfig().set_out_special(False, False, 31)
    b.host.pio_compat()
    b.host.sm_init(0, cfg.set_out_pins(2, 5))
    b.run(1)   # the forced initial jump still sets EXEC_STALLED for one cycle
    assert b.bus.read(exec_addr(0)) == cfg.execctrl
    force(b, 0, 0xa0eb)      # MOV OSR, ~NULL
    force(b, 0, 0x6005)      # OUT PINS, 5
    assert b.model.pads_out == 0x7c
    for bad in (-1, 32):
        with pytest.raises(ValueError):
            cfg.set_out_special(True, True, bad)


@pytest.mark.parametrize("right", [True, False])
@pytest.mark.parametrize("dest", [isa.OUT_PINS, isa.OUT_PINDIRS])
def test_all_selectors_before_mapping(right, dest):
    """The enable can be outside OUT_COUNT, never outside the OUT data."""
    b = Sim()
    b.host.pio_compat()
    # Rotate the low field across the wrap so that bit 2 reaches pin 0.
    for sel, width in product(range(32), (3, 7, 16, 31, 32)):
        cfg = (SMConfig().set_out_pins(30, 5).set_out_shift(right, False, 32)
               .set_out_special(False, True, sel))
        b.host.sm_set_config(1, cfg)
        for enabled in (False, True):
            # Reset the pad by another writer. The discarded OSR bits are ones.
            field = (0x1c & ~(1 << sel)) | (int(enabled) << sel)
            field &= (1 << width) - 1
            extra = (1 << (32 - width)) - 1
            word = (extra << width | field) if right else (field << (32 - width) | extra)
            b.host.sm_set_pins(0, 0, 7, dirs=dest == isa.OUT_PINDIRS)
            b.host.put(1, word)
            force(b, 1, isa.encode_pull())
            force(b, 1, isa.encode_out(dest, width))
            want = (field >> 2) & 7 if enabled and sel < width else 0
            got = b.model.pad_out if dest == isa.OUT_PINS else b.model.pad_oe
            assert got == want, (sel, width, enabled, hex(word), want, got)
            assert b.model.sm[1].osr_cnt == width


def test_release_does_not_force_a_pin_low_or_disable_it():
    b = Sim()
    h = b.host
    h.pio_compat()
    h.sm_set_pindirs(0, 1, 1)
    h.sm_init(3, SMConfig().set_out_pins(0, 1).set_out_special(True, True, 1))
    h.put(3, 0b00_11)
    force(b, 3, 0x80a0)
    force(b, 3, 0x6002)
    h.sm_set_pins(0, 0, 1)
    assert b.model.pad_out == b.model.pad_oe == 1
    force(b, 3, 0x6002)
    b.run(5)
    assert b.model.pad_out == b.model.pad_oe == 1
    h.sm_set_pins(0, 0, 1)
    assert b.model.pad_out == 0 and b.model.pad_oe == 1


def test_lower_write_survives_hidden_and_restart_releases():
    b = Sim()
    h = b.host
    h.pio_compat()
    for i in (1, 2, 3):
        h.sm_init(i, SMConfig().set_set_pins(0, 3).set_out_special(True, False, 0))
    for i, data in ((3, 6), (2, 5), (1, 4)):
        force(b, i, 0xe000 | data)
        assert b.model.pad_out == 6
    for i, want in ((3, 5), (2, 4), (1, 4)):
        h.sm_restart(1 << i)
        b.run(1)
        assert b.model.pad_out == want
    h.sm_set_pins(0, 1, 7)
    assert b.model.pad_out == 1


def test_side_set_wins_without_becoming_sticky():
    b = Sim()
    b.host.pio_compat()
    cfg = (SMConfig().set_set_pins(0, 3).set_sideset_pins(1)
           .set_sideset(2, optional=True).set_out_special(True, True, 31))
    b.host.sm_init(2, cfg)
    force(b, 2, 0xf007)      # SET PINS, 7 SIDE 0
    b.run(1)
    assert b.out[-2:] == [5, 7]
    force(b, 2, 0xf020)      # SET X, 0 SIDE 0
    b.run(1)
    assert b.out[-2:] == [5, 7]
    force(b, 2, 0xf022)
    assert b.model.sm[2].x == 2


def test_blocked_out_keeps_old_write_until_refill():
    b = Sim()
    h = b.host
    h.pio_compat()
    h.load_program([0xe000], 0)
    h.load_program([0x6002], 1)
    h.sm_init(0, SMConfig().set_set_pins(0, 1).set_wrap(0, 0))
    h.sm_init(1, SMConfig().set_out_pins(0, 1).set_out_shift(True, True, 2)
              .set_wrap(0, 0).set_out_special(True, True, 1))
    h.put(1, 3)
    h.enable_in_sync(3)
    b.run(10)
    assert b.out[-10:] == [0] + [1] * 9
    h.put(1, 1)               # disabled write despite data bit 0 = one
    b.run(3)
    assert b.out[-4:] == [1, 1, 0, 0]


@pytest.mark.parametrize("word,legacy,observed", [(0xa0fb, 0, 0xffffffff), (0xa0f9, 21, 0x57ffffff)])
def test_reserved_mov_uses_both_operations(word, legacy, observed):
    b = Sim()
    for mode, want in ((0, legacy), (1, legacy), (2, observed), (3, observed), (0, legacy)):
        b.bus.write(MODE, mode)
        force(b, 0, 0xe035)
        force(b, 0, word)
        assert b.bus.read(R.sm_reg(0, R.SM_DBG_OSR)) == want


def test_only_the_forced_delay_is_optional():
    b = Sim()
    for setting in (True, False):
        b.host.pio_compat(False, ignore_delay=setting)
        b.host.sm_init(0, SMConfig().set_sideset_pins(4).set_sideset(1).set_clkdiv(19))
        force(b, 0, 0xf725)  # SET X, 5 SIDE 1 [7], machine disabled
        sm = b.model.sm[0]
        assert sm.x == 5 and b.model.pads_out == 16
        assert sm.delay == (0 if setting else 7)
        b.host.load_program([0xe721], 0)
        b.host.sm_restart(1)
        b.host.enable_in_sync(1)
        b.run(1)
        assert sm.x == 1 and sm.delay == 7
        b.host.set_enabled(1, False)


def test_padding_hides_only_the_virtual_inputs():
    b = Sim()
    b.pads_in = 0x3412
    b.host.pin_match({0: 0}, second=True)
    b.bus.write(R.IRQ_FORCE, 0xa5)
    b.run(5)
    for setting in (False, True, False):
        b.host.pio_compat(False, pad_inputs=setting)
        want = 0x3412 if setting else 0x40a53412
        assert b.bus.read(R.PINS) == want
        force(b, 1, 0xa020)   # MOV X, PINS
        assert b.model.sm[1].x == want
        assert b.bus.read(R.IRQ) == 0xa5


@pytest.mark.parametrize("dirs", [False, True])
def test_remap_and_sdk_helper_drop_the_saved_claim(dirs):
    b = Sim()
    h = b.host
    h.pio_compat()
    cfg = SMConfig().set_set_pins(0, 1).set_out_special(True, False, 0)
    h.sm_init(2, cfg)
    force(b, 2, isa.encode_set(isa.SET_PINDIRS if dirs else isa.SET_PINS, 1))
    # The address belongs to the mapper, just downstream of the saved data.
    h.sm_set_config(2, cfg.set_set_pins(3, 1))
    b.run(1)
    level = lambda: b.model.pad_oe if dirs else b.model.pad_out
    assert level() == 9
    h.sm_set_pins(0, 0, 9, dirs=dirs)
    assert level() == 8
    h.sm_set_pins(2, 1, 1, dirs=dirs)
    assert b.bus.read(exec_addr(2)) == cfg.execctrl
    h.sm_set_pins(0, 0, 9, dirs=dirs)
    assert level() == 0


def test_mov_and_set_replace_the_previous_mapping_and_destination():
    b = Sim()
    h = b.host
    h.pio_compat()
    h.sm_init(1, SMConfig().set_set_pins(0, 2).set_out_pins(2, 3).set_out_special(True, True, 31))
    force(b, 1, isa.encode_set(isa.SET_PINDIRS, 3))
    h.sm_set_pindirs(0, 0, 3)
    assert b.model.pad_oe == 3
    force(b, 1, 0xa00b)  # MOV PINS, ~NULL
    h.sm_set_pindirs(0, 0, 3)
    h.sm_set_pins(0, 0, 31)
    assert b.model.pad_oe == 0 and b.model.pad_out == 28
    force(b, 1, 0xe002)
    h.sm_set_pins(0, 0, 31)
    assert b.model.pad_out == 2
