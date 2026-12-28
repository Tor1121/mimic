# SPDX-License-Identifier: Apache-2.0
"""A laptop for the model: USB host on two pads, Ethernet sender on a third.

The USB side is written from chapters 7 and 8 of the specification
(mimic.peers_usb) and the Ethernet side from IEEE 802.3 (tests/eth_10base_t).
Neither knows anything of the programs under test."""
from collections import deque
from struct import pack

from eth_10base_t import edges, frame
from mimic import peers_usb as usb

DM, DP, RD = 2, 3, 6
PERIOD = 20834                  # ps, one 48 MHz clock
HALF = PERIOD // 2


def total(data):
    n = sum(data[i] << 8 | data[i + 1] for i in range(0, len(data), 2))
    while n >> 16:
        n = (n & 65535) + (n >> 16)
    return n


def udp(report, ident, *, src=(169, 254, 41, 37), dst=(169, 254, 255, 255), ttl=128, flags=0, sport=48000,
        dport=47000, mac=bytes.fromhex("28ee520a1b3c"), to=b"\xff" * 6, mark=b"MIMIC-RX\x01\x08"):
    """The packet Windows makes of one sendto() to the subnet's broadcast address."""
    addr = bytes(src) + bytes(dst)
    data = mark + report
    ip = pack("!BBHHHBBH", 0x45, 0, 28 + len(data), ident, flags, ttl, 17, 0)
    ip = ip[:10] + pack("!H", total(ip + addr) ^ 65535) + addr
    head = pack("!HHH", sport, dport, 8 + len(data))
    check = total(addr + pack("!HH", 17, 8 + len(data)) + head + data + b"\0" * (len(data) & 1)) ^ 65535
    return to + mac + b"\x08\x00" + ip + head + pack("!H", check or 65535) + data


def padded(body):
    return body + bytes(max(0, 60 - len(body)))


def chatter(k=0):
    """What a Windows adapter says by itself: ARP, multicast names, router and neighbour questions."""
    mac = bytes.fromhex("28ee520a1b3c")
    v6 = bytes.fromhex("fe80000000000000") + bytes(range(8))
    out = [
        padded(b"\xff" * 6 + mac + bytes.fromhex("0806000108000604 0001") + mac + bytes([0, 0, 0, 0]) + bytes(6)
               + bytes([169, 254, 41, 37])),
        padded(bytes.fromhex("333300000016") + mac + bytes.fromhex("86dd600000000024 0001") + v6
               + bytes.fromhex("ff020000000000000000000000000016") + bytes(36)),
        padded(bytes.fromhex("333300000002") + mac + bytes.fromhex("86dd6000000000103aff") + v6
               + bytes.fromhex("ff020000000000000000000000000002") + bytes(16)),
        udp(bytes(range(60)), 77 + k, dst=(224, 0, 0, 251), ttl=1, sport=5353, dport=5353, mark=b"",
            to=bytes.fromhex("01005e0000fb")),
        udp(bytes(68), 78 + k, sport=137, dport=137, mark=b""),
        udp(bytes(300), 79 + k, sport=68, dport=67, mark=b"", src=(0, 0, 0, 0), dst=(255, 255, 255, 255)),
        udp(bytes(160), 80 + k, dst=(239, 255, 255, 250), ttl=1, sport=50123, dport=1900, mark=b"",
            to=bytes.fromhex("01005e7ffffa")),
        udp(bytes(i * 7 & 255 for i in range(1472)), 81 + k, sport=50124, dport=5000, mark=b""),    # the longest there is
        mac * 5,                                                                    # shorter than any frame may be
    ]
    return out


def sof(number):
    body = usb.lsb_first(number & 2047, 11)
    return usb.lsb_first(0xA5, 8) + body + usb.crc(body, 5, 0x05)


class Laptop:
    """Give `pads` and `mid` to mimic.sim.Sim. script(laptop, h) is the USB
    host's generator; laptop.say(body, after) puts a frame on the cable."""
    def __init__(self, script, ppm=60, usb_ppm=-120, jitter=0.1, seed=5):
        self.n, self.level, self.ppm, self.seed = 0, 0, ppm, seed
        self.queue, self.busy_until, self.frames = deque(), 0, 0
        self.drive = lambda: (0, 0)
        self.host = usb.Host(lambda h: script(self, h), 4 / (1 + usb_ppm / 1e6), 4, jitter=jitter, seed=seed)

    def attach(self, sim):
        self.sim = sim

    def say(self, body, after=0, damage=False):
        """Queue a frame `after` clocks from now, or after the one before it
        and the gap between frames. Returns the clock at which it ends."""
        raw = frame(body)
        if damage:
            raw = raw[:20] + bytes([raw[20] ^ 4]) + raw[21:]
        begin = max(self.n + 2 + after, self.busy_until)
        start = begin * PERIOD / 1000 + (self.frames * 7 % 20)
        self.frames += 1
        for ns, level in edges(raw, start=start, ppm=self.ppm, jitter=4, seed=self.seed + self.frames):
            ps = round(ns * 1000)
            self.queue.append((ps + (ps % HALF == 0), level))
        end = begin + round((len(raw) + 8) * 8 * 4.8)
        self.busy_until = end + round(96 * 4.8) + 6         # the pause every sender must leave
        return end

    def _line(self, t):
        while self.queue and self.queue[0][0] <= t:
            _, self.level = self.queue.popleft()
        return self.level << RD

    def mid(self):
        return self._line(self.n * PERIOD) | 1 << DP

    def end(self):
        """The Ethernet line at the clock edge after mid()."""
        return self._line(self.n * PERIOD + HALF)

    def pads(self):
        model = self.sim.model
        out, oe = model.pads_out, model.pads_oe
        assert oe & ~(3 << DM) == 0, "only the USB pair is ever driven"
        pair = oe >> DM & 3
        assert pair in (0, 3)
        sample = (out >> DM & 1, out >> DP & 1) if pair else None
        dm, dp = self.host.clock(sample)
        if sample is not None:
            assert (dm, dp) == (0, 1), "both ends drive the USB pair"
            dm, dp = sample
        value = self.end() | dm << DM | dp << DP
        self.n += 1
        return value
