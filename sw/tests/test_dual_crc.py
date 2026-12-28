"""Process both ends of an actual packet while the same bits are on the wire."""
import binascii

import pytest

from mimic import regs as R
from mimic.asm import assemble
from util import Bench, EXAMPLES, start
from test_crc import line_bits, lsb_first, send_bits


@pytest.mark.parametrize("tx_aux", [False, True])
@pytest.mark.parametrize("flip", [None, 0, 71, 72, 87])
def test_both_ends_of_a_crc16_usb_frame(tx_aux, flip):
    # The two shipped programs normally take turns using the first CRC unit.
    # Give the transmitter only the payload. Feed its output to the receiver.
    b = Bench()
    b.host.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
    b.host.crc_route(8 if tx_aux else 4)
    progs = assemble((EXAMPLES / "crc.pio").read_text())
    common = dict(set_pins=(24, 3), crc=(), clkdiv_int_frac=(4,), enable=False)
    start(b, progs["crc_send"], sm=3, out_pins=(13, 1), sideset_pins=(13,),
          out_shift=(True, True, 32), fifo_join=("tx",), **common)
    start(b, progs["crc_check"], sm=2, in_pins=(13,), in_shift=(True, True, 32),
          jmp_pin=(R.VPIN_CRC_OK if tx_aux else R.VPIN_AUX_OK,), **common)
    b.host.sm_set_pins(3, 1 << 13, 1 << 13)
    bits = lsb_first(b"123456789")
    send_bits(b, 3, len(bits) - 2, bits)
    b.host.put(2, len(bits) + 15)
    b.pads_in = 1 << 13
    begin = len(b.out)
    b.host.enable_in_sync(12)
    first = None
    for clock in range(16 * 96):
        level = b.out[-1] >> 13 & 1
        if first is None and not level:
            first = clock
        if first is not None and (clock - first) // 16 - 1 == flip:
            level ^= 1
        b.pads_in = level << 13
        b.run(1)
    assert line_bits(b.wave(13)[begin:], 88) == bits + lsb_first(b"\xc8\xb4")
    assert b.model.irq == (1 if flip is None else 2)
    assert (b.host.crc_value(16, aux=not tx_aux) == 0x800D) == (flip is None)
    assert b.bus.read(R.CRC_ROUTE) == (8 if tx_aux else 4)


@pytest.mark.parametrize("mask", range(16))
def test_ownership_banks_stalls_and_route_interlock(mask):
    b = Bench()
    b.host.crc_route(mask)
    b.host.crc_config(0, 16, 0x1021, init=0x1357)
    b.host.crc_config(1, 16, 0x1021, init=0x2468)
    for sm in range(4):
        control = 5 if mask & (1 << sm) else 1
        start(b, f".program bits\n set pins, {control}\n.wrap_target\n out x, 1\n.wrap",
              sm=sm, set_pins=(24, 3), out_shift=(False, True, 8), host_width=(8,),
              crc=(), tx=(sm + 1,), enable=False)
    b.host.enable_in_sync(15)
    b.run(2)
    b.bus.write(R.CRC_ROUTE, ~mask)
    b.run(20)
    assert b.bus.read(R.CRC_ROUTE) == (5 << 16 if mask else 0) | mask
    for aux, group, init in [(False, 15 ^ mask, 0x1357), (True, mask, 0x2468)]:
        first = (group & -group).bit_length()
        expected = binascii.crc_hqx(bytes([first]), init) if first else 0
        assert b.host.crc_value(16, aux=aux) == expected


def test_bad_route_is_refused_before_it_can_move_a_machine():
    b = Bench()
    for bad in (-1, 16, 0x80000002):
        with pytest.raises(ValueError):
            b.host.crc_route(bad)
        assert b.bus.read(R.CRC_ROUTE) == 0


def test_clear_releases_both_active_owners():
    b = Bench()
    b.host.crc_route(1 << 3)
    for sm in (2, 3):
        start(b, ".program own\n set pins, 7\n hold:\n jmp hold", sm=sm,
              set_pins=(24, 3), crc=())
    b.run(8)
    assert b.bus.read(R.CRC_CTRL) >> 16 == 7
    assert b.bus.read(R.CRC_ROUTE) == (7 << 16) | 8
    b.host.clear()
    assert b.bus.read(R.CRC_ROUTE) == 0
    assert b.bus.read(R.CRC_CTRL) == 0
