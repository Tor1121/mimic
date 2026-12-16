"""The same external devices for the model and DE10 wrapper tests.

hold(low, clocks) grounds the indicated chip pads for that many clocks
and returns the resolved levels. All other open-drain lines have pull-ups.
"""
from mimic import peers_usb as usb
from mimic.drivers.usb_keyboard import CONFIG, REPORT

SENSOR = bytes.fromhex("28efbeadde000027")


class OneWire:
    """Pico master and a second physical device on pad 0."""
    def __init__(self, hold, mhz):
        self.hold, self.mhz = hold, mhz

    def pulse(self, low, total=70):
        self.hold(1, low * self.mhz)
        if low < 15:
            sample = self.hold(0, (15 - low) * self.mhz) & 1
            low = 15
        else:
            sample = 0
        assert self.hold(0, (total - low) * self.mhz) & 1
        return sample

    def scan(self):
        found, todo = [], [[]]
        while todo:
            path = todo.pop()
            self.hold(1, 480 * self.mhz)
            # Check Mimic's presence independently of the neighbour.
            assert not self.hold(0, 70 * self.mhz) & 1
            self.hold(0, 410 * self.mhz)
            for k in range(8):
                self.pulse(6 if (0xF0 >> k) & 1 else 60)
            active = True
            for k in range(64):
                bit = (SENSOR[k // 8] >> (k % 8)) & 1
                a = self.pulse(30 if active and not bit else 6)
                b = self.pulse(30 if active and bit else 6)
                assert (a, b) != (1, 1)
                if k == len(path):
                    if a == b:
                        todo.append(path + [1])
                    path.append(a)
                self.pulse(6 if path[k] else 60)
                active = active and path[k] == bit
            found.append(sum(v << k for k, v in enumerate(path)).to_bytes(8, "little"))
            assert len(found) <= 2
        return found


class I2C:
    """100 kHz controller. Count clocks that SCL stays low after release."""
    SDA, SCL = 16, 32

    def __init__(self, hold):
        self.hold = hold
        self.waits = []

    def bit(self, value):
        low = 0 if value else self.SDA
        self.hold(low | self.SCL, 240)
        for wait in range(0, 2400, 24):
            if self.hold(low, 24) & self.SCL:
                break
        else:
            raise AssertionError("SCL never released")
        self.waits.append(wait)
        data = self.hold(low, 216)
        self.hold(low | self.SCL, 12)
        return int(bool(data & self.SDA))

    def readfrom(self, address, count):
        assert (address, count) == (0x42, 1)
        self.hold(0, 240)
        self.hold(self.SDA, 240)
        self.hold(self.SDA | self.SCL, 240)
        for k in range(7, -1, -1):
            self.bit(((address * 2 + 1) >> k) & 1)
        assert self.bit(1) == 0
        data = 0
        for _ in range(8):
            data = (data << 1) | self.bit(1)
        self.bit(1)                            # NACK
        self.hold(self.SCL | self.SDA, 240)
        self.hold(self.SDA, 240)
        assert self.hold(0, 240) & 48 == 48
        assert self.waits[:9] == [0] * 9 and self.waits[10:] == [0] * 8
        assert 750 <= self.waits[9] <= 820, self.waits
        return bytes([data])


def computer(switches):
    """A small enumeration and three interrupt reports at four clocks/bit."""
    def script(h):
        yield from h.idle(32)
        yield from h.reset(2000)
        yield from h.idle(1500)
        for address, setup, expected in (
            (0, usb.get_descriptor(1, 0, 8), bytes.fromhex("1201100100000008")),
            (0, [0, 5, 37, 0, 0, 0, 0, 0], b""),
            (37, usb.get_descriptor(1, 0, 18), bytes.fromhex("120110010000000809120100000100010001")),
            (37, usb.get_descriptor(2, 0, 34), CONFIG),
            (37, [0, 9, 1, 0, 0, 0, 0, 0], b""),
            (37, [0x81, 6, 0, 0x22, 0, 0, len(REPORT), 0], REPORT),
        ):
            answer = yield from usb.control(h, address, setup, gap=150, tries=200)
            assert answer == expected, (setup, answer)
            yield from h.idle(1500)
        for mask, pid, keys in ((0, "DATA0", bytes(8)), (21, "DATA1", bytes([0, 0, 4, 6, 8, 0, 0, 0])),
                                (0, "DATA0", bytes(8))):
            switches(mask)
            for _ in range(100):
                yield from h.idle(400)
                yield from h.send(usb.token("IN", 37, 1))
                reply = yield from h.receive()
                if reply != usb.handshake("NAK"):
                    break
            assert usb.unpack_data(reply) == (pid, keys), (mask, usb.unpack_data(reply))
            yield from h.idle(3)
            yield from h.send(usb.handshake("ACK"))
        yield from h.idle(100)

    return usb.Host(script, 4, 4)


def check_printout(script, lines):
    """Compare all non-digest lines, including the REPL result of finite runs."""
    from pathlib import Path
    import re
    sheet = (Path(__file__).resolve().parents[2] / "docs/bench-session.md").read_text()
    section = sheet.split("`%s.run(h)`" % script.__name__)[1]
    expected = re.search(r"```text\n(.*?)\n```", section, re.S).group(1).splitlines()
    actual = lines if script.__name__ == "keyboard_demo" else lines + ["True"]
    assert actual == expected, (actual, expected)
