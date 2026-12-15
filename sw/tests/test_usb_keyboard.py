"""A host enumerates an HID interface and polls its switches on IN 1."""

import pytest

from mimic import peers_usb as usb
from mimic.drivers.usb_keyboard import CONFIG, HID, REPORT, Keyboard, report
from test_usb_full_speed import Pair
from test_usb_reports import poll


def test_report_array():
    for mask in range(32):
        data = report(mask)
        n = bin(mask).count("1")
        assert len(data) == 8 and data[:2] == bytes(2)
        assert data[2 + n:] == bytes(6 - n)
        keys = data[2:2 + n]
        assert all(4 <= k <= 8 for k in keys)
        assert len(set(keys)) == n
        assert sum(1 << (k - 4) for k in keys) == mask


@pytest.mark.parametrize("endpoint", [None, 2])
def test_needs_endpoint_one(endpoint):
    wire = Pair(lambda h: h.idle(1), interrupt_in=endpoint)
    with pytest.raises(ValueError):
        Keyboard(wire.device, 0x1234, 1)


@pytest.mark.parametrize("interval,offset", [(48, 0.0025), (640, -0.0025)])
def test_control_requests_while_keys_are_pending(interval, offset):
    log = []
    addr = 37
    levels = now = 0
    zero = bytes(8)
    ace = bytes([0, 0, 4, 6, 8, 0, 0, 0])
    nak = usb.handshake("NAK")

    def poll_keys(h, expected):
        yield from poll(h, addr, 1, expected, gap=interval + 16)

    def read(h, request, answer):
        assert (yield from usb.control(h, addr, request)) == answer

    def script(h):
        nonlocal levels, now
        yield from usb.enumerate_device(log, addr, reset_bits=max(100, interval))(h)
        for kind, body in ((0x21, HID), (0x22, REPORT)):
            yield from read(h, [0x81, 6, 0, kind, 0, 0, 255, 0], body)
        yield from poll_keys(h, usb.data("DATA0", zero))
        yield from poll_keys(h, nak)
        levels = 0x15
        yield from h.idle(interval)
        # Control reads and a request for the wrong interface leave IN 1 alone.
        yield from read(h, [0xA1, 1, 0, 1, 0, 0, 8, 0], ace)
        yield from read(h, [0x81, 6, 0, 0x22, 1, 0, 255, 0], "STALL")
        yield from poll_keys(h, usb.data("DATA1", ace))
        yield from read(h, [0x21, 10, 0, 2, 0, 0, 0, 0], b"")
        yield from read(h, [0xA1, 2, 0, 0, 0, 0, 1, 0], b"\x02")
        # The caller supplies milliseconds. Two units of four milliseconds.
        now = 7
        yield from poll_keys(h, nak)
        now = 8
        yield from poll_keys(h, usb.data("DATA0", ace))
        levels = 0
        yield from poll_keys(h, usb.data("DATA1", zero))
        # A new configuration cancels a pending key and resets the PID.
        levels = 2
        yield from h.idle(interval)
        yield from read(h, [0, 9, 0, 0, 0, 0, 0, 0], b"")
        yield from poll_keys(h, nak)
        levels = 1
        yield from read(h, [0, 9, 1, 0, 0, 0, 0, 0], b"")
        yield from poll_keys(h, usb.data("DATA0", report(1)))
        yield from h.reset(max(200, interval))
        yield from h.idle(interval)
        yield from poll(h, addr, 1, None)
        yield from poll(h, 0, 1, nak)
        yield from h.idle(100)

    wire = Pair(script, interrupt_in=1, offset=offset)
    keyboard = Keyboard(wire.device, 0x1234, 1)

    class Service:
        def poll(self):
            keyboard.poll(levels, now)

    wire.run(Service(), every=interval, limit=200_000)
    assert keyboard.control.configuration == wire.device.addr == 0
    dev = dict(log)["device"]
    assert dev[4:8] == bytes([0, 0, 0, 8])
    cfg = dict(log)["configuration"]
    assert cfg == CONFIG and cfg[2] == len(cfg) == 34
    assert cfg[13:17] == bytes([1, 3, 0, 0])
    assert cfg[-7:] == bytes([7, 5, 129, 3, 8, 0, 10])
