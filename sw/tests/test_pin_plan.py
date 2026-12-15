"""Disjoint output windows and the timing of four simultaneous programs."""

import pytest

from mimic import isa, regs as R
from mimic.asm import assemble, assemble_one
from mimic.host import SMConfig
from mimic.pins import check_outputs, output_mask
from util import Bench, EXAMPLES, decode_uart, example


def test_pad_windows():
    assert output_mask(SMConfig()) == 0
    assert output_mask(SMConfig().set_out_pins(31, 4)) == 7
    assert output_mask(SMConfig().set_out_pins(30, 63)) == 0xffff
    assert output_mask(SMConfig().set_set_pins(29, 7)) == 3
    assert output_mask(SMConfig().set_set_pins(14, 5)) == 0xc000
    assert output_mask(SMConfig().set_set_pins(24, 3).set_crc()) == 0
    c = SMConfig().set_sideset_pins(7)
    assert output_mask(c.set_sideset(0, True)) == 0
    assert output_mask(c.set_sideset(1, True)) == 0
    assert output_mask(c.set_sideset(7, True)) == 0x780
    assert output_mask(c.set_sideset(7, True, True)) == 0x80
    assert output_mask(c.set_sideset_pins(31)) == 7
    assert output_mask(SMConfig().set_out_pins(31, 0).set_coder()) == 1


def test_mask_matches_the_pads_written_by_forced_instructions():
    b = Bench()
    for base in range(32):
        for count in range(8):
            c = SMConfig().set_set_pins((base + 7) % 32, count)
            c.set_sideset_pins((base + 16) % 32)
            c.set_sideset(count, optional=bool(count & 1), pindirs=bool(count & 2))
            c.set_out_pins(base, (base + 3 * count) % 33)
            b.host.sm_set_config(0, c)
            for high in (True, False):
                ds = 31 if high else 16 * (count & 1)
                op = isa.MOV_OP_INVERT if high else isa.MOV_OP_NONE
                b.host.sm_exec(0, isa.encode_mov(isa.MOVD_PINS, op, isa.SRC_NULL, ds))
                b.host.sm_exec(0, isa.encode_set(isa.SET_PINS, 31 if high else 0, ds))
                b.run(1)
                assert b.out[-1] | b.oe[-1] == (output_mask(c) if high else 0)


def test_one_writer_many_readers():
    a = SMConfig().set_out_pins(4, 1).set_sideset_pins(4).set_sideset(1)
    b = SMConfig().set_in_pins(4).set_jmp_pin(4)
    assert check_outputs({0: a, 2: b, 3: b}) == {0: 16, 2: 0, 3: 0}
    b.set_sideset_pins(4).set_sideset(1, pindirs=True)
    with pytest.raises(ValueError, match="GPIO4"):
        check_outputs({0: a, 2: b})
    c = SMConfig().set_out_pins(3, 1).set_coder()
    with pytest.raises(ValueError, match="GPIO4"):
        check_outputs({0: c, 1: a})
    with pytest.raises(ValueError):
        check_outputs({4: c})


def test_manchester_second_half_reaches_beyond_the_out_count():
    b = Bench()
    p = assemble_one(".program pulse\n pull block\n out pins, 1\n nop\n")
    cfg = SMConfig.for_program(p).set_out_pins(31, 0).set_coder()
    with pytest.raises(ValueError, match="GPIO0"):
        check_outputs({0: cfg, 1: SMConfig().set_set_pins(0, 1)})
    b.host.coder_config(manchester=True, stuff=0)
    b.host.load_program(p, 0)
    b.host.sm_init(0, cfg)
    b.host.sm_set_pindirs(0, 1, 1)
    b.host.put(0, 0)
    b.host.set_enabled(1)
    b.run(4)
    # OUT has zero width. The following tick still inverts the pair
    # across pin 31 and pad zero.
    assert b.wave(0)[-4:] == [0, 0, 1, 1]


def test_host_output_overrides():
    for p in (8, 9, 10):
        c = SMConfig().set_set_pins(p, 1)
        assert check_outputs({2: c}) == {2: 1 << p}
        with pytest.raises(ValueError, match="quad read"):
            check_outputs({2: c}, quad_reads=True)
    with pytest.raises(ValueError, match="host IRQ"):
        check_outputs({2: c}, host_irq=True)
    with pytest.raises(ValueError, match="host MISO"):
        check_outputs({2: SMConfig().set_out_pins(11, 1)})
    assert check_outputs({1: SMConfig().set_in_pins(11)}, True, True) == {1: 0}


def test_four_simultaneous_programs():
    # Choose dividers that keep all four busy for about 1,000 clocks.
    progs = [example("uart_tx"), example("spi_mode0"),
             assemble((EXAMPLES / "wiegand.pio").read_text())["wiegand_tx"], example("ps2_tx")]
    cfg = {i: SMConfig.for_program(p) for i, p in enumerate(progs)}
    cfg[0].set_out_pins(0, 1).set_sideset_pins(0).set_out_shift(True, False, 32)
    cfg[1].set_out_pins(1, 1).set_in_pins(1).set_sideset_pins(2)
    cfg[1].set_out_shift(False, True, 8).set_in_shift(False, True, 8)
    cfg[2].set_set_pins(3, 2).set_out_shift(False, True, 32)
    cfg[3].set_out_pins(5, 1).set_sideset_pins(6).set_out_shift(True, False, 32)
    for sm, div in enumerate((4, 8, 1, 5)):
        cfg[sm].set_clkdiv_int_frac(div)
    masks = check_outputs(cfg, host_irq=True, quad_reads=True)
    assert masks == {0: 1, 1: 6, 2: 24, 3: 96}

    uart = [0x55, 0x3e, 0xa7]
    spi = [0x12, 0xa5, 0xff, 0]
    # PS/2 uses open-drain directions. Each byte here has odd parity.
    keys = [0x1c, 0x32, 0x23]
    tx = [uart, [v << 24 for v in spi], [25, 0xaa551180],
          [0x3ff ^ (v << 1) for v in keys]]

    def drive(enabled):
        b = Bench()
        b.bus.write(R.SYSCFG, 1)  # SPI loopback
        for sm, p in enumerate(progs):
            b.host.load_program(p, sm)
            b.host.sm_init(sm, cfg[sm])
            if sm != 3:
                b.host.sm_set_pins(sm, 0 if sm == 1 else masks[sm], masks[sm])
                b.host.sm_set_pindirs(sm, masks[sm], masks[sm])
            for word in tx[sm]:
                b.host.put(sm, word)
        b.host.enable_in_sync(enabled)
        b.run(1100)
        return b

    full = drive(15)
    for sm, mask in masks.items():
        solo = drive(1 << sm)
        assert len(full.out) == len(solo.out)
        for together, alone in ((full.out, solo.out), (full.oe, solo.oe)):
            assert [v & mask for v in together] == [v & mask for v in alone]
    assert decode_uart(full.wave(0)[-1100:], 32) == uart
    assert [full.host.get(1) & 255 for _ in spi] == spi
    pulses = [(v >> 3) & 3 for v in full.out[-1100:] if (v & 24) != 24]
    assert pulses == [1 if tx[2][1] & (1 << k) else 2 for k in range(31, 5, -1) for _ in range(2)]
    # Each PS/2 falling edge samples the open-drain data line.
    oe = full.oe[-1100:]
    bits = [int(not (z & 32)) for a, z in zip(oe, oe[1:]) if (z & 64) and not (a & 64)]
    assert bits == [(v << 1 | 1024) >> k & 1 for v in keys for k in range(11)]
