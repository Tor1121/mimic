"""Whole-core check of packet prefixes, independently of formal initial state.

Run via verif/replay's recorder plugin as described in the report.
"""
from pathlib import Path

import pytest

from mimic import peers_usb as peer
from mimic.asm import assemble
from mimic.drivers.usb_device import UsbDevice
from mimic.host import Host, ModelBus
from mimic.model import Mimic

ROOT = Path(__file__).resolve().parents[3]
SOURCE = (ROOT / "sw/examples/usb_device.pio").read_text()
REQUEST = bytes.fromhex("80 06 00 01 00 00 12 00")  # GET_DESCRIPTOR(device)


@pytest.mark.parametrize("full,width,early,mutant,expected", [
    (False, 16, False, False, 65), (False, 32, False, False, 49),
    (False, 36, False, False, 45), (False, 32, False, True, 113),
    (True, 8, False, False, 17), (True, 8, False, True, 33),
    (True, 4, False, False, 21), (True, 3, False, False, None),
    (True, 8, True, False, 21), (True, 7, True, False, None),
])
def test_setup(full, width, early, mutant, expected):
    source = SOURCE.replace("\ngo:\n", "\ngo:\n    nop [15]\n") if mutant else SOURCE
    m = Mimic()
    UsbDevice(Host(ModelBus(m, pads=lambda: 2)), assemble(source), int(full),
              48_000_000 if full else 24_000_000, full_speed=full)
    bit = 4 if full else 16
    # Run the real SETUP token, link, DATA0, CRC and handshake machines.
    idle = (0, 1)
    symbols = ([idle] * 10 + peer.symbols(peer.token("SETUP", 0, 0))
               + [idle] * 4 + peer.symbols(peer.data("DATA0", REQUEST))[:-3])
    assert symbols[-1] == (1, 0)
    for index, (a, b) in enumerate(symbols):
        # Move the final K-to-SE0 edge one sample earlier in the second pair.
        length = bit - int(early and index == len(symbols) - 1)
        for _ in range(length):
            m.step(a | b << 1)
    for k in range(width):
        m.step(0)
        if k == 1:
            assert m.crc_ok and not m.pads_oe & 3
            if full:
                assert m.sm[1].pc == (21 if early else 19) and m.match_q
                assert m.sm[1].x and m.sm[1].y and not m.sm[1].wdt_cnt
    first = None
    for age in range(18 * bit):
        assert m.pads_oe & 3 in (0, 3)
        if expected is None:
            assert not m.pads_oe & 3
        pair = m.pads_out & 3 if m.pads_oe & 3 else 2
        if pair == 1:
            first = age
            break
        m.step(pair)
    assert first == expected
