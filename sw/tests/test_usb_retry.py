"""Missing or damaged host handshakes must not advance a control transfer."""

import pytest

from mimic import peers_usb as usb
from mimic.drivers.usb_device import Control, UsbDevice
from test_usb_full_speed import ADDR, DESCRIPTORS, ENUMERATION, HZ, PROGRAMS, Pair


def read(h, address=ADDR, tries=14):
    for _ in range(tries):
        yield from h.idle(18)
        yield from h.send(usb.token("IN", address, 0))
        packet = yield from h.receive()
        if packet != usb.handshake("NAK"):
            return packet
    raise AssertionError("no IN data")


class Sender:
    def __init__(self, dev):
        self.dev = dev

    def poll(self):
        self.dev.sent()


@pytest.mark.parametrize("offset,every", [(-0.0025, 31), (0.0025, 640), (0, 32)])
def test_retry_mode_still_enumerates(offset, every):
    log = []
    wire = Pair(usb.enumerate_device(log, ADDR, reset_bits=max(100, every)), retry=True, offset=offset)
    control = Control(wire.device, DESCRIPTORS)
    wire.run(control, every)
    assert log == ENUMERATION
    assert wire.device.addr == ADDR and control.configuration == 1


@pytest.mark.parametrize("i", range(9))
def test_only_a_complete_ack_advances_the_queue(i):
    raw = bytes.fromhex("ff f8 00 4b 00 33 3f ff")[:i]
    pid = "DATA1" if i % 2 else "DATA0"
    expected = usb.data(pid, raw)
    ack = usb.handshake("ACK")

    def transfer(h):
        h.t = i / 9
        for wrong in (None, usb.handshake("NAK"), ack[:-1], ack + [0], [1 - ack[0]] + ack[1:]):
            assert (yield from read(h)) == expected
            if wrong is not None:
                yield from h.idle(2)
                yield from h.send(wrong)
        assert (yield from read(h)) == expected
        yield from h.idle(2 + i % 5)
        yield from h.send(ack)
        yield from h.idle(50)
        yield from h.send(usb.token("IN", ADDR, 0))
        assert (yield from h.receive()) == usb.handshake("NAK")

    wire = Pair(transfer, addr=ADDR, retry=True, dp=1 + i % 7, offset=(-1)**i * 0.0025,
                jitter=0.22, seed=i)
    # Retransmission uses the bytes originally queued, even for a mutable argument.
    data = bytearray(raw)
    wire.device.queue(pid, data)
    data[:] = bytes(i)
    wire.run(Sender(wire.device), every=31 + i)
    assert wire.device.sent()


@pytest.mark.parametrize("every", [32, 679])
def test_control_repeats_just_the_missing_packet(every):
    reply = bytes(range(21))
    req = b"\x80\x06\x00\x01\0\0\x15\0"

    def transfer(h):
        yield from h.idle(8)
        yield from h.send(usb.token("SETUP", ADDR, 0))
        yield from h.idle(3)
        yield from h.send(usb.data("DATA0", req))
        assert (yield from h.receive()) == usb.handshake("ACK")
        for i, confirm in ((0, True), (1, False), (1, True), (2, True)):
            assert (yield from read(h)) == usb.data("DATA0" if i % 2 else "DATA1", reply[i*8:i*8+8])
            if confirm:
                yield from h.idle(3)
                yield from h.send(usb.handshake("ACK"))
            else:
                yield from h.idle(18)
        yield from h.idle(24)
        yield from h.send(usb.token("OUT", ADDR, 0))
        yield from h.idle(3)
        yield from h.send(usb.data("DATA1", b""))
        assert (yield from h.receive()) == usb.handshake("ACK")
        yield from h.idle(182)
    wire = Pair(transfer, addr=ADDR, retry=True)
    wire.run(Control(wire.device, {(1, 0): reply}), every=every)
    assert wire.device.sent()


def test_can_ask_for_the_status_packet_at_the_old_address_again():
    def transfer(h):
        expected = usb.data("DATA1", b"")
        assert (yield from read(h, 0)) == expected
        yield from h.idle(48)
        assert (yield from read(h, 0)) == expected
        yield from h.idle(3)
        yield from h.send(usb.handshake("ACK"))
        yield from h.idle(24)
        yield from h.send(usb.token("IN", ADDR, 0))
        assert (yield from h.receive()) == usb.handshake("NAK")
    wire = Pair(transfer, retry=True)
    wire.device.queue("DATA1", then_addr=ADDR)
    wire.run(Sender(wire.device))
    assert wire.device.sent() and wire.device.addr == ADDR


def test_must_choose_full_speed_before_host_access():
    with pytest.raises(ValueError):
        UsbDevice(None, PROGRAMS, 5, HZ, retry=True)


def test_new_setup_discards_the_unconfirmed_reply():
    # The peer asks something else while the firmware is asleep.
    request = b"\x80\x00\0\0\0\0\x02\0"

    def transfer(h):
        assert (yield from read(h)) == usb.data("DATA1", b"previous")
        yield from h.idle(30)
        yield from h.send(usb.token("SETUP", ADDR, 0))
        yield from h.idle(3)
        yield from h.send(usb.data("DATA0", request))
        assert (yield from h.receive()) == usb.handshake("ACK")
        assert (yield from read(h)) == usb.data("DATA1", bytes(2))
        yield from h.idle(4)
        yield from h.send(usb.handshake("ACK"))
        yield from h.idle(32)

    wire = Pair(transfer, addr=ADDR, retry=True)
    wire.device.queue("DATA1", b"previous")
    wire.run(Control(wire.device, {}), every=1500)
    assert wire.device.sent()


def test_a_late_ack_or_a_cancel_cannot_complete_the_next_transfer():
    def transfer(h):
        assert (yield from read(h)) == usb.data("DATA1", b"late")
        yield from h.idle(18)
        yield from h.send(usb.handshake("ACK"))
        yield from h.idle(100)
        assert (yield from read(h)) == usb.data("DATA1", b"late")
        yield from h.idle(100)

    wire = Pair(transfer, addr=ADDR, retry=True)
    for name, payload in [("DATA1", bytes(9)), ("ACK", b"")]:
        with pytest.raises(ValueError):
            wire.device.queue(name, payload)
    wire.device.queue("DATA1", b"late")
    wire.run(Sender(wire.device))
    assert not wire.device.sent()
    assert wire.device.cancel() and wire.device.sent()


@pytest.mark.parametrize("offset", [-0.003, 0, 0.003])
def test_ack_and_in_token_across_the_clock(offset):
    payload = b"\xff" * 8
    for phase in range(16):
        def transfer(h):
            h.t = phase / 16
            assert (yield from read(h)) == usb.data("DATA0", payload)
            yield from h.idle(1 + phase % 6)
            yield from h.send(usb.handshake("ACK"))
            yield from h.idle(30)

        wire = Pair(transfer, addr=ADDR, dp=1 + phase % 7, retry=True, offset=offset, jitter=0.22, seed=phase)
        wire.device.queue("DATA0", payload)
        wire.run()
        assert wire.device.sent()
