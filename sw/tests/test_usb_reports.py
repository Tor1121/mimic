"""Two IN endpoints, at the same address, with one pending packet each."""
import random

import pytest

import sigrok
from mimic import peers_usb as usb
from mimic.drivers.usb_device import Control, UsbDevice
from test_usb_full_speed import ADDR, DESCRIPTORS, ENUMERATION, HZ, PROGRAMS, Pair, check_endings, sof


def poll(h, addr, endpoint, expect, gap=4):
    yield from h.idle(gap)
    yield from h.send(usb.token("IN", addr, endpoint))
    assert (yield from h.receive()) == expect
    if expect and len(expect) > 8:
        yield from h.idle(3)
        yield from h.send(usb.handshake("ACK"))


@pytest.mark.parametrize("address,pad,endpoint", [(1, 1, 15), (ADDR, 4, 1), (127, 7, 9)])
def test_choose_between_two_ready_packets(address, pad, endpoint):
    zero = b"control!"
    key = b"\0\0\x04\0\0\0\0\0"
    nak = usb.handshake("NAK")

    def transfer(h):
        yield from h.idle(16)
        yield from poll(h, address ^ 1, endpoint, None)
        yield from poll(h, address, endpoint ^ 2, None)
        for which in (0, 10, 22):
            token = usb.token("IN", address, endpoint)
            token[which] ^= 1
            yield from h.idle(4)
            yield from h.send(token)
            assert (yield from h.receive()) is None
        yield from poll(h, address, endpoint, usb.data("DATA0", key))
        yield from poll(h, address, endpoint, nak)
        yield from poll(h, address, 0, usb.data("DATA1", zero))
        yield from poll(h, address, 0, nak)
        yield from h.idle(10)

    wire = Pair(transfer, dp=pad, addr=address, interrupt_in=endpoint)
    report = wire.device.interrupt
    assert report.sent()
    with pytest.raises(ValueError):
        report.queue(b"short")
    wire.device.queue("DATA1", zero)
    report.queue(key)
    assert not report.sent()
    with pytest.raises(ValueError):
        report.queue(key)
    wire.run()
    assert report.sent() and wire.device.sent()


@pytest.mark.parametrize("offset,every", [(-0.0025, 31), (0, 40), (0.0025, 640)])
def test_control_address_change_and_enumeration(offset, every):
    log = []
    host = usb.enumerate_device(log, ADDR, reset_bits=max(100, every))

    def transfer(h):
        yield from host(h)
        # The interrupt endpoint followed SET_ADDRESS, including its token CRC.
        yield from poll(h, 0, 1, None, 12)
        yield from poll(h, ADDR, 1, usb.handshake("NAK"))

    wire = Pair(transfer, interrupt_in=1, offset=offset)
    control = Control(wire.device, DESCRIPTORS)
    wire.run(control, every=every)
    assert log == ENUMERATION
    assert wire.device.addr == ADDR and control.configuration == 1


def alternating_reports():
    key = bytes.fromhex("02 00 04 00 00 00 00 00")
    release = bytes(8)
    nak = usb.handshake("NAK")

    active = False

    def transfer(h):
        nonlocal active
        yield from h.idle(64)
        yield from poll(h, ADDR, 0, usb.handshake("STALL"))
        yield from poll(h, ADDR, 3, nak)
        active = True
        yield from h.idle(128)
        yield from poll(h, ADDR, 3, usb.data("DATA0", key))
        yield from h.idle(64)
        yield from poll(h, ADDR, 3, usb.data("DATA1", release))
        yield from poll(h, ADDR, 3, nak)

    wire = Pair(transfer, addr=ADDR, interrupt_in=3)
    report = wire.device.interrupt
    wire.device.stall()
    todo = [key, release]

    class Service:
        def poll(self):
            if active and todo and report.sent():
                report.queue(todo.pop(0))

    wire.run(Service(), every=25)
    assert not todo and report.sent()
    return wire.wave


def test_report_packet_endings():
    check_endings(alternating_reports(), 12)


@pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
def test_independent_stall_and_report_toggle():
    wave = alternating_reports()
    spec = "usb_signalling:dp=0:dm=1:signalling=full-speed,usb_packet"
    packets = sigrok.decode(wave, HZ, spec, "usb_packet=packet", channels=2, idle=1, lead=80)
    assert [p.split()[0] for p in packets] == ["IN", "STALL", "IN", "NAK", "IN", "DATA0", "ACK",
                                               "IN", "DATA1", "ACK", "IN", "NAK"]
    assert packets[5] == "DATA0 [ 02 00 04 00 00 00 00 00 ]"


@pytest.mark.parametrize("offset", [-0.003, -0.0005, 0.0005, 0.003])
def test_interleave_control_and_reports(offset):
    for i in range(16):
        gap = 1 + i % 4
        ep, addr = 1 + i % 15, (17 * i + 35) % 128
        rng = random.Random(i)
        payload = (b"12345678", b"\xff" * 8, bytes(8), bytes(rng.getrandbits(8) for _ in range(8)))[i % 4]

        def transfer(h):
            h.t = i / 16
            yield from h.idle(80)
            descriptor = bytes([128, 6, 0, 1, 0, 0, 18, 0])
            assert (yield from usb.control(h, addr, descriptor, gap=gap + 10)) == DESCRIPTORS[(1, 0)]
            yield from poll(h, addr, 0, usb.handshake("NAK"), 16)
            yield from poll(h, addr, ep, usb.data("DATA0", payload), gap)
            yield from poll(h, addr, ep, usb.handshake("NAK"), gap + 2)
            yield from poll(h, addr, 0, usb.handshake("NAK"), gap)

        wire = Pair(transfer, addr=addr, dp=1 + i % 7, interrupt_in=ep,
                    offset=offset, jitter=0.22, seed=i)
        wire.device.interrupt.queue(payload)
        wire.run(Control(wire.device, DESCRIPTORS), every=31+i)
        assert wire.device.interrupt.sent()


@pytest.mark.parametrize("options", [dict(full_speed=False, interrupt_in=1),
                                     dict(full_speed=True, interrupt_in=0),
                                     dict(full_speed=True, interrupt_in=16),
                                     dict(full_speed=True, retry=True, interrupt_in=1)])
def test_bad_options_before_any_write(options):
    with pytest.raises(ValueError):
        UsbDevice(None, PROGRAMS, 5, HZ, **options)


@pytest.mark.parametrize("offset", [-0.003, 0, 0.003])
def test_minimum_interpacket_gap(offset):
    # A packet already ends with one bit of J. Add one idle bit for
    # the two-bit interval. An unrelated packet raises no handshake IRQ.
    for phase in range(8):
        def transfer(h):
            h.t = phase / 8
            yield from h.idle(35)
            for other in (sof(2047), usb.handshake("ACK"), usb.token("IN", ADDR ^ 1, 1),
                          usb.token("IN", ADDR, 3)):
                yield from h.send(other)
                yield from poll(h, ADDR, 1, usb.handshake("NAK"), 1)
                yield from h.idle(1)

        Pair(transfer, addr=ADDR, dp=phase % 7 + 1, interrupt_in=1, offset=offset,
             jitter=0.22, seed=phase).run()


def test_all_last_bytes_through_the_same_store_slot():
    # Exercise the last stuffing opportunity before the CRC, and after
    # its last bit. Ensure the next packet starts with the first word.
    def packet(i):
        return bytes([0xFF, i, 0xAA, 0x55, 0, 0xFF, 0xFF, i])

    def transfer(h):
        yield from h.idle(40)
        for i in range(256):
            pid = "DATA0" if i % 2 == 0 else "DATA1"
            yield from poll(h, ADDR, 1, usb.data(pid, packet(i)), 40)

    wire = Pair(transfer, addr=ADDR, interrupt_in=1)
    report = wire.device.interrupt

    class Producer:
        i = 0

        def poll(self):
            if self.i < 256 and report.sent():
                report.queue(packet(self.i))
                self.i += 1

    producer = Producer()
    wire.run(producer, every=31, limit=300_000)
    assert producer.i == 256 and report.sent()
