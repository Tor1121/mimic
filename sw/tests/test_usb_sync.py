"""Ignored full-speed packets must leave room for the next real SETUP."""
import pytest

from mimic import peers_usb as usb
from test_usb_full_speed import ADDR, Pair, sof


@pytest.mark.parametrize("mode", [{}, {"interrupt_in": 1}, {"retry": True}])
def test_no_receive_words_during_long_nak_run(mode):
    setup = bytes([0x80, 6, 0, 1, 0, 0, 18, 0])
    nak = usb.handshake("NAK")

    def requests(h):
        yield from h.idle(15)
        for i in range(100):
            if i % 25 == 0:
                yield from h.send(sof(i))
                assert (yield from h.receive()) is None
                yield from h.idle(6)
            yield from h.send(usb.token("IN", ADDR, 0))
            assert (yield from h.receive()) == nak
            yield from h.idle(8)
        yield from h.send(usb.token("SETUP", ADDR, 0))
        yield from h.idle(3)
        yield from h.send(usb.data("DATA0", setup))
        assert (yield from h.receive()) == usb.handshake("ACK")

    wire = Pair(requests, addr=ADDR, **mode)
    wire.run()   # no driver reads during the poll loop
    assert wire.bench.host.rx_level(1) == 3  # two payload words and the token
    assert wire.device.request() == ("SETUP", setup)
    assert wire.device.request() is None


def test_next_sync_does_not_push_a_truncated_packet():
    def client(h):
        yield from h.idle(32)
        for i in range(6):
            yield from h.send(usb.token("SETUP", ADDR, 0))
            yield from h.idle(3)
            # Exactly 31 bits after the PID. No complete payload word.
            yield from h.send(usb.data("DATA0", bytes([i, 0]))[:-1])
            assert (yield from h.receive()) is None
            yield from h.idle(7)
            yield from h.send(usb.token("IN", ADDR, 0))
            assert (yield from h.receive()) == usb.handshake("NAK")
            yield from h.idle(7)

    wire = Pair(client, addr=ADDR)
    wire.run()
    assert wire.bench.host.rx_empty(1)
