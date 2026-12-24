"""Independent full-speed peripheral and Ethernet peer. Observe only pins."""
from struct import unpack
from zlib import crc32

from mimic import peers_usb as usb
from mimic.sim import Sim

from relay import prepare, forward

FAULTS = ("crc", "bit", "toggle", "pid", "short", "long", "max", "sync", "stuff",
          "eop", "end_k", "end_se0", "end_se1", "se1", "nak", "silence")


def _usb(bits):
    # The helper puts the low-idle line first. Here this is D-.
    return [lo | hi << 1 for lo, hi in usb.symbols(bits)]


def _drive(bits):
    return [2] + [v for v in _usb(bits) for _ in range(4)]


def sof_token(number):
    body = usb.lsb_first(number, 11)
    return usb.lsb_first(0xA5, 8) + body + usb.crc(body, 5, 0x05)


def _response(report, pid, fault):
    if fault == "silence":
        return []
    if fault == "nak":
        return _usb(usb.handshake("NAK"))
    if fault == "short":
        report = report[:-1]
    if fault == "max":
        report += bytes([255] * (64 - len(report)))
    if fault == "long":
        report += bytes([1])
    if fault == "toggle":
        pid = "DATA0" if pid == "DATA1" else "DATA1"
    bits = usb.data(pid, report)
    if fault == "pid":
        bits[3] ^= 1
    if fault == "bit":
        bits[8] ^= 1
    if fault == "crc":
        bits[-1] ^= 1
    wave = _usb(bits)
    if fault == "sync":
        wave[4] ^= 3
    if fault == "se1":
        # Keep D- unchanged. This error is invisible to a one-line decoder.
        wave[wave.index(1, 16)] = 3
    if fault == "end_k":
        wave[-1] = 1
    if fault == "end_se0":
        wave[-1] = 0
    if fault == "end_se1":
        wave[-1] = 3
    if fault == "eop":
        wave[-3] = 1
    if fault == "stuff":
        # Remove a mandatory zero transition. Reverse every level starting
        # at that bit, so all subsequent NRZI bits still decode as before.
        i = next(k for k in range(7, len(wave) - 3)
                 if len(set(wave[k-7:k])) == 1)
        wave[i:-3] = [v ^ 3 for v in wave[i:-3]]
    return wave


def _sum(data):
    return sum(unpack("!" + "H" * (len(data) // 2), data)) % 65535


def receive(levels, repeat=False):
    """Require exact differential samples and verify all three checksums."""
    assert len(levels) == (3088 if repeat else 2786)
    assert levels[0] == 0
    wave = levels[1:]
    raw = bytearray(80 if repeat else 72)
    # Sample one and three quarters through each nominal bit.
    for i in range(len(raw) * 8):
        first, last = [wave[(i * 24 + offset) // 5] for offset in (6, 18)]
        assert first in (1, 2) and first ^ last == 3
        raw[i // 8] |= (last & 1) << (i % 8)
    # Check all clocks, including the end pulse and return to idle.
    for clock, sample in enumerate(wave):
        half = (10 * clock + 5) // 24
        if half < 16 * len(raw):
            bit = (raw[half // 16] >> ((half // 2) % 8)) & 1
            expected = 1 + (bit ^ (half & 1))
        else:
            expected = 1 if half < 16 * len(raw) + 6 else 0
        assert sample == expected, (clock, sample, expected)
    assert raw[:8] == bytes([0x55] * 7 + [0xD5])
    assert crc32(raw[8:]) == 0x2144DF1C
    mac, ip, datagram = raw[8:22], raw[22:42], raw[42:-4]
    assert mac == bytes.fromhex("020000000002 020000000001 0800")
    length = 34 if repeat else 26
    assert _sum(ip) == 0 and ip[:10] == bytes([69, 0, 0, length + 20, 0, 0, 64, 0, 64, 17])
    assert ip[12:] == bytes([192, 0, 2, 1, 192, 0, 2, 2])
    assert unpack("!HHH", datagram[:6]) == (47000, 48000, length)
    assert datagram[6:8] != bytes(2)
    assert _sum(ip[12:] + bytes([0, 17, 0, length]) + datagram) == 0
    assert datagram[8:10] == bytes([1, 8])
    if repeat:
        assert datagram[10:18] == b"MIMIC\x01\x0b\x01"
    for i in (length - 16, length - 8):
        assert all((datagram[j] ^ datagram[j + 4]) == 255 for j in range(i, i + 4))
    return bytes(datagram[-16:-12] + datagram[-8:-4]), bytes(raw)


def decode(levels, repeat=False):
    return receive(levels, repeat)[0]


class Probe:
    """Reply only after checking every sample of the chip's IN token."""
    def __init__(self, report, *, address=11, endpoint=1, pid="DATA0", gap=14, fault=None,
                 repeat=False, frame_number=None):
        self.repeat = repeat
        self.sof = [2] + _drive(sof_token(frame_number)) if frame_number is not None else None
        self.sof_start = self.sof_end = self.token_start = None
        self.token = [2] * int(repeat) + _drive(usb.token("IN", address, endpoint))
        self.gap = gap
        self.answer = [v for v in _response(report, pid, fault) for _ in range(4)]
        self.time = self.packets = 0
        self.usb, self.ether = [], []
        self.raw = None
        self.start = self.usb_end = self.ether_start = self.ether_end = self.ack_start = None

    def sample(self, oe, out):
        assert not oe & ~0x3C, (self.time, oe)
        us, eth = (oe >> 2) & 3, (oe >> 4) & 3
        assert us in (0, 3) and eth in (0, 3)
        t = self.time
        self.time += 1
        if eth:
            assert self.ether_end is None
            if self.ether_start is None:
                self.ether_start = t
            self.ether.append((out >> 4) & 3)
        elif self.ether and self.ether_end is None:
            self.ether_end = t
        if not us and self.usb:
            if self.sof is not None and self.sof_end is None:
                assert self.usb == self.sof
                self.sof_end = t
            elif self.packets == 0:
                assert self.usb == self.token
                self.start = t - 4 + self.gap
                self.packets = 1
            else:
                assert self.packets == 1 and self.usb == _drive(usb.handshake("ACK"))
                self.usb_end = t
                self.packets = 2
            self.usb = []
        line = 2
        if self.start is not None and 0 <= t - self.start < len(self.answer):
            assert not us, "USB contention"
            line = self.answer[t - self.start]
        if us:
            if self.packets == 0 and not self.usb:
                if self.sof is not None and self.sof_end is None:
                    self.sof_start = t
                else:
                    self.token_start = t
            if self.packets == 1 and not self.usb:
                self.ack_start = t + 1  # actual K after one J clock
            line = (out >> 2) & 3
            self.usb.append(line)
        return (line << 2) | int(t < 4)

    @property
    def ack_gap(self):
        return self.ack_start - (self.start + len(self.answer) - 4)

    @property
    def sof_gap(self):
        # The repeated token has two clocks of J before its first K.
        return self.token_start + 2 - (self.sof_end - 4)

    def check(self, expected, *, duplicate=False):
        assert not duplicate or expected is not None
        assert not self.usb and self.start is not None
        if self.sof is not None:
            assert self.sof_end is not None and self.token_start - self.sof_start == 323
            assert self.sof_gap >= 8
        if expected is None or duplicate:
            if duplicate:
                assert self.packets == 2 and 8 <= self.ack_gap <= 30
            else:
                assert self.packets == 1 and self.ack_start is None
            assert not self.ether and self.ether_start is None
        else:
            assert self.packets == 2 and 8 <= self.ack_gap <= 30
            assert self.ether_start is not None and self.ether_end is not None
            data, self.raw = receive(self.ether, self.repeat)
            assert data == expected
        return True


class Traffic:
    def __init__(self, bus):
        self.bus = bus
        self.reads = self.writes = 0

    def write(self, addr, data):
        self.writes += 1
        self.bus.write(addr, data)

    def read(self, addr):
        self.reads += 1
        return self.bus.read(addr)

    def idle(self, cycles):
        self.bus.idle(cycles)


def run_chip(report, *, address=11, endpoint=1, pid="DATA0", assisted=False, spi=False, **kwargs):
    line = None

    def wire():
        return 8 if line is None else line.sample(sim.model.pads_oe, sim.model.pads_out)

    sim = Sim(pads=wire, spi=spi)
    config = dict(address=address, endpoint=endpoint, pid=pid)
    prepare(sim.host, assisted=assisted, **config)
    sim.host.bus = service = Traffic(sim.host.bus)
    line = Probe(report, **config, **kwargs)
    sim.run(832)
    if assisted:
        forward(sim.host)
    sim.run(3200)
    return sim, line, service
