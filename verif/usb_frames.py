"""Full-speed USB through reset, enumeration and keyboard polls with 1 ms frames.

From sw, after building verif/replay, run

    PYTHONPATH=tests:../verif/replay:. python3 -m pytest -q -s -p recorder ../verif/usb_frames.py

Use the same host delays as keyboard_latency.py. This takes more than
six million chip clocks. It includes real-time digital reset and recovery
durations. It does not simulate the physical interface or SPI wiring.
"""

from mimic import peers_usb as usb
from mimic.drivers.usb_keyboard import Keyboard, REPORT, descriptors, report
from test_usb_full_speed import Pair, sof


MS = 48_000
ADDR = 27


class Frames:
    def __init__(self, host):
        self.host = host
        self.send = host.send
        self.receive = host.receive
        self.next_frame = None
        self.times = []

    def until(self, clock):
        """Allow waiting for a fraction of a bit after a reply."""
        h = self.host
        assert h.n <= clock
        while h.n < clock:
            h.n += 1
            h.t += 1
            assert (yield (0, 1)) is None

    def reset(self, bits):
        start = self.host.n
        yield from self.host.reset(bits)
        assert self.host.n - start == MS * 10
        self.next_frame = self.host.n + 128
        self.times.append([])

    def frame(self):
        yield from self.until(self.next_frame)
        times = self.times[-1]
        assert not times or self.host.n == times[-1] + MS
        times.append(self.host.n)
        self.next_frame += MS
        # Exercise rollover during recovery.
        yield from self.send(sof((2040 + len(times)) % 2048))
        assert (yield from self.receive()) is None

    def idle(self, bits):
        end = self.host.n + 4 * bits
        # Keep 40 us clear at the end of each frame. Defer the next
        # transaction if needed. Never lengthen the three-bit gaps
        # separating a token, its data and the host's ACK.
        if self.next_frame is not None and bits != 3:
            while self.next_frame < end + 1920:
                yield from self.frame()
                end = max(end, self.host.n + 32)
        yield from self.until(end)


def test_frames():
    levels = 0
    device = descriptors(0x1234, 1)

    def script(host):
        nonlocal levels
        h = Frames(host)
        events = []
        enumerate_device = usb.enumerate_device(
            events, ADDR, reset_bits=120_000, recovery_bits=120_000, gap=500, tries=400)
        yield from enumerate_device(h)
        expected = [device[1, 0][:8], b"", device[1, 0][:16], device[1, 0],
                    device[2, 0][:9], device[2, 0], device[3, 0], device[3, 1],
                    "STALL", "STALL", b"", bytes([1])]
        assert [v for k, v in events] == expected
        request = [0x81, 6, 0, 0x22, 0, 0, 255, 0]
        assert (yield from usb.control(h, ADDR, request, gap=500, tries=400)) == REPORT

        polls = []
        for change, reply in [(31, "DATA0"), (31, "DATA1"), (0, "NAK"), (0, "DATA0")]:
            for _ in range(10):
                yield from h.frame()
            yield from h.until(h.times[-1][-1] + 400)
            polls.append(host.n)
            yield from h.send(usb.token("IN", ADDR, 1))
            got = yield from h.receive()
            if reply == "NAK":
                assert got == usb.handshake("NAK")
            else:
                assert got == usb.data(reply, report(levels))
                yield from h.idle(3)
                yield from h.send(usb.handshake("ACK"))
            levels = change
        yield from h.idle(64)
        assert len(h.times) == 2 and len(h.times[0]) >= 10 and len(h.times[1]) >= 60
        assert all(b - a == 10 * MS for a, b in zip(polls, polls[1:]))
        print("frames", sum(map(len, h.times)), "replies", len(host.turnaround),
              "turnaround", min(host.turnaround), max(host.turnaround))

    wire = Pair(script, interrupt_in=1)
    keyboard = Keyboard(wire.device, 0x1234, 1)
    bus = wire.bench.host.bus

    def slow(func):
        def access(*args):
            wire.bench.run(MS // 20)
            return func(*args)
        return access

    bus.read, bus.write = slow(bus.read), slow(bus.write)

    class Service:
        def poll(self):
            keyboard.poll(levels, len(wire.wave) // MS)

    wire.run(Service(), every=MS, limit=16_000_000)
