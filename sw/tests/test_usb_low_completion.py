"""A token-shaped word must not complete a low-speed SETUP."""

import struct

import pytest

from test_usb_device import Bus, setup_then_data, token_word


@pytest.mark.parametrize("every", [19, 10000])
@pytest.mark.parametrize("damaged", [False, True])
@pytest.mark.parametrize("offset", [-0.015, 0, 0.015])
def test_low_speed_out_in_payload(every, damaged, offset):
    # A slow host only sees the FIFO after the CRC. A fast one can
    # see the token-shaped word while the CRC is still on the wire.
    alias = struct.pack("<BBHI", 0xc0, 0x41, 1, token_word("OUT"))
    line, _, _ = setup_then_data(offset, alias, damage=-1 if damaged else None)
    wire = Bus(line)
    seen = []
    stop = len(line.wave) + 160
    while wire.i < stop:
        wire.b.run(min(every, stop - wire.i))
        event = wire.dev.request()
        if event is not None:
            seen.append(event)
    assert seen == ([] if damaged else [("SETUP", alias)])
    assert wire.dev.request() is None


def test_checked_setup_and_status_can_wait_together():
    from mimic import peers_usb as usb
    from test_usb_device import ADDR

    alias = struct.pack("<BBHI", 0xc0, 0x41, 1, token_word("OUT"))
    line, _, _ = setup_then_data(0, alias)
    line.idle(30).send(usb.token("OUT", ADDR, 0)).idle(3).send(usb.data("DATA1", []))
    dev = Bus(line).run().dev
    assert dev.request() == ("SETUP", alias)
    assert dev.request() == ("OUT", b"")
    assert dev.request() is None


def test_false_setup_between_status_packets():
    from mimic import peers_usb as usb
    from test_usb_device import ADDR, BIT, DP, DM

    # Four words can also mean an empty OUT, two words with no valid
    # token, and another empty OUT. The third word looks like SETUP.
    alias = struct.pack("<II", 0, token_word("SETUP"))
    bad = usb.data("DATA0", alias)
    bad[-1] ^= 1
    line = usb.Line(BIT, DP, DM).idle(8)
    for pid, data in (("OUT", usb.data("DATA1", [])), ("SETUP", bad), ("OUT", usb.data("DATA1", []))):
        line.send(usb.token(pid, ADDR, 0)).idle(3).send(data).idle(30)
    dev = Bus(line).run().dev
    assert dev.request() == ("OUT", b"")
    assert dev.request() is None
