"""Payload words are never evidence of a completed USB transfer."""
import struct

import pytest

from mimic import peers_usb as usb
from mimic import regs as R
from mimic.drivers.usb_device import token_word
from test_usb_full_speed import ADDR, Pair


def setup(h, payload, damaged=False):
    yield from h.send(usb.token("SETUP", ADDR, 0))
    yield from h.idle(3)
    data = usb.data("DATA0", payload)
    if damaged:
        data[-1] ^= 1
    yield from h.send(data)
    assert (yield from h.receive()) == (None if damaged else usb.handshake("ACK"))


@pytest.mark.parametrize("mode", [{}, {"retry": True}, {"interrupt_in": 1}])
@pytest.mark.parametrize("offset,every", [(-0.0025, 13), (0, 19), (0.0025, 29)])
def test_token_inside_payload(mode, offset, every):
    # A legal vendor request can contain the complete token of an OUT
    # in wIndex and wLength. Poll while those bytes are still arriving.
    alias = struct.pack("<BBHI", 0xc0, 0x41, 1, token_word("OUT", ADDR))
    other = struct.pack("<II", token_word("SETUP", ADDR), token_word("SETUP", ADDR))

    def transactions(h):
        yield from h.idle(28)
        yield from setup(h, alias)
        yield from h.idle(40)
        # The previous packet left the completion flag set. A fresh
        # token must withdraw it even when this packet fails its CRC.
        yield from setup(h, alias, damaged=True)
        yield from h.idle(40)
        yield from setup(h, other)
        yield from h.idle(40)
        yield from h.send(usb.token("OUT", ADDR, 0))
        yield from h.idle(3)
        yield from h.send(usb.data("DATA1", b""))
        assert (yield from h.receive()) == usb.handshake("ACK")
        yield from h.idle(32)

    wire = Pair(transactions, addr=ADDR, offset=offset, **mode)
    seen = []

    class Service:
        def poll(self):
            event = wire.device.request()
            if event is not None:
                seen.append(event)

    wire.run(Service(), every=every)
    assert seen == [("SETUP", alias), ("SETUP", other), ("OUT", b"")]
    assert wire.device.request() is None


def test_last_word_arrives_during_flag_read(monkeypatch):
    alias = struct.pack("<II", token_word("OUT", ADDR), token_word("OUT", ADDR))

    def transactions(h):
        yield from h.idle(16)
        yield from setup(h, alias)

    wire = Pair(transactions, addr=ADDR)
    bench = wire.bench
    while bench.host.rx_level(1) < 2:
        bench.run(3)
        assert len(wire.wave) < 700
    original = bench.bus.read
    delayed = []

    def read(addr):
        if addr == R.IRQ and not delayed:
            # The first two words have been drained over the host bus.
            # Let the CRC, token and ACK finish before sampling IRQ.
            assert bench.host.rx_empty(1)
            bench.run(240)
            delayed.append(bench.host.rx_level(1))
        return original(addr)

    monkeypatch.setattr(bench.bus, "read", read)
    assert wire.device.request() is None
    assert delayed == [1]
    assert wire.device.request() == ("SETUP", alias)
    assert wire.device.request() is None
    assert wire.host.done and not wire.host.babble
