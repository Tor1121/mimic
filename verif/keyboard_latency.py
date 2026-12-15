"""Run the full-speed keyboard with a slow host servicing SPI.

From sw, after building verif/replay, run

    PYTHONPATH=tests:../verif/replay:. python3 -m pytest -q -p recorder ../verif/keyboard_latency.py

Model a 50 µs delay at every register access and 1 ms between driver
polls. The bus peer keeps running through these delays, querying IN 1
every 10 ms. This tests scheduling in software, with no physical SPI.
"""

from mimic import peers_usb as usb
from mimic.drivers.usb_keyboard import Keyboard, REPORT, report
from test_usb_full_speed import Pair


def test_slow_keyboard():
    log = []
    addr = 21
    ms = 48_000
    levels = 0

    def read_keys(h, expect):
        yield from h.idle(120_000)
        yield from h.send(usb.token("IN", addr, 1))
        got = yield from h.receive()
        assert got == expect
        if got != usb.handshake("NAK"):
            yield from h.idle(3)
            yield from h.send(usb.handshake("ACK"))

    def script(h):
        nonlocal levels
        yield from usb.enumerate_device(log, addr, reset_bits=3*ms//4, recovery_bits=ms//4,
                                        tries=400, gap=500)(h)
        assert dict(log)["get configuration"] == b"\1"
        request = [0x81, 6, 0, 0x22, 0, 0, 255, 0]
        assert (yield from usb.control(h, addr, request, tries=400, gap=500)) == REPORT
        yield from read_keys(h, usb.data("DATA0", report(0)))
        levels = 31
        yield from read_keys(h, usb.data("DATA1", report(31)))
        yield from read_keys(h, usb.handshake("NAK"))
        levels = 0
        yield from read_keys(h, usb.data("DATA0", report(0)))
        yield from h.idle(100)

    wire = Pair(script, interrupt_in=1)
    keyboard = Keyboard(wire.device, 0x1234, 1)
    bus = wire.bench.host.bus
    read, write = bus.read, bus.write

    def slow(func):
        def access(*args):
            wire.bench.run(ms // 20)
            return func(*args)
        return access

    bus.read, bus.write = slow(read), slow(write)

    class Driver:
        def poll(self):
            keyboard.poll(levels, len(wire.wave) // ms)

    wire.run(Driver(), every=ms, limit=12_000_000)
