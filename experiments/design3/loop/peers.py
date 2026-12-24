# SPDX-License-Identifier: Apache-2.0
"""Independent USB function, IPv4/UDP peer and digital pin decoders."""
from dataclasses import dataclass
from hashlib import sha256
from math import ceil
from struct import iter_unpack, pack, unpack
from zlib import crc32

from eth_10base_t import edges, frame
from experiments.design2.ethernet48.line48 import sample_frame
from mimic import peers_usb as usb

CLOCK = 48_000_000
COLUMNS = ["clock", "mid", "pads", "out", "oe", "peer"]
IN_FAULTS = ("usb_crc", "usb_sync", "usb_toggle", "usb_se1", "usb_eop",
             "usb_short", "usb_long", "usb_stuff", "usb_nak", "usb_silence")
RX_FAULTS = ("fcs", "fcs_only", "mirror", "ip", "udp", "disabled", "port", "length",
             "short", "long", "reflect", "net_silence", "balanced", "balanced_tail")
ACK_FAULTS = ("no_ack", "nak", "ack_sync", "ack_se1", "ack_eop", "ack_j")
FAULTS = IN_FAULTS + RX_FAULTS + ACK_FAULTS
MAC = (bytes.fromhex("020000000001"), bytes.fromhex("020000000002"))
IP = (bytes.fromhex("c0000201"), bytes.fromhex("c0000202"))
PORT = (47000, 48000)
TX_MARKER = bytes.fromhex("54580413ad49fbec52b6")
SERIES_MARKER = bytes.fromhex("2ea95d9ed156a261")


@dataclass(frozen=True)
class Options:
    fault: str = ""
    gap_in: int = 18       # at the host, IN EOP first J to response K
    gap_ack: int = 18      # at the host, second DATA first J to ACK K
    gap_net: int = 510     # after Ethernet TX release, in system clocks
    phase: int = 0         # 24 bins spanning one RX sample time
    ppm: int = 100         # independent Ethernet sender
    jitter: float = 5.0    # ns


def checksum(data):
    """One's-complement checksum, including carry out of the last word."""
    total = sum(x for x, in iter_unpack("!H", data))
    while total > 65535:
        total = (total >> 16) + (total & 65535)
    return total ^ 65535


def _change(data, n, mask=1):
    result = bytearray(data)
    result[n] ^= mask
    return bytes(result)


def reply_frame(report, fault="", *, ident=0):
    """The remote application builds its answer after receiving the request."""
    assert len(report) == 8
    content = b"\x01\x08"
    for n in (0, 4):
        block = report[n:n+4]
        content += block + bytes(255-x for x in block)
    hdr = pack("!HHHHH", 0x4500, 46, ident, 0x4000, 0x4011)
    address = IP[1] + IP[0]
    ip = hdr + pack("!H", checksum(hdr + b"\0\0" + address)) + address
    ports = pack("!HHH", PORT[1], PORT[0] + (fault == "port"), len(content)+8)
    udp = checksum(address + b"\x00\x11" + ports[4:] + ports + b"\0\0" + content) or 65535
    body = MAC[0] + MAC[1] + b"\x08\x00" + ip + ports + pack("!H", udp) + content
    if fault in ("mirror", "ip", "udp", "length"):
        body = _change(body, {"mirror": 48, "ip": 24, "udp": 40, "length": 39}[fault])
    if fault in ("balanced", "balanced_tail"):
        # Swap unequal words in distinct pairs. Both Internet
        # checksums still pass. Only the complement invariant fails.
        n = 44 if fault == "balanced" else 52
        k = n + (2 if body[n:n+2] != body[n+2:n+4] else 6)
        changed = bytearray(body)
        changed[n:n+2], changed[k:k+2] = changed[k:k+2], changed[n:n+2]
        body = bytes(changed)
    if fault == "disabled":
        body = body[:40] + b"\0\0" + body[42:]
    if fault == "short":
        body = body[:-1]
    if fault == "long":
        body += b"\x00"
    wire = frame(body)
    if fault == "fcs_only":
        return _change(wire, -1)
    return _change(wire, 45) if fault == "fcs" else wire


def network(raw, *, returning=False, marker=TX_MARKER):
    """Decode destination through FCS. Check the application independently."""
    side = int(returning)
    assert len(raw) == (64 if side else 64 + len(marker))
    assert crc32(raw) == 0x2144DF1C
    assert raw[:14] == MAC[1-side] + MAC[side] + b"\x08\x00"
    ip, udp = raw[14:34], raw[34:-4]
    assert checksum(ip) == 0
    assert ip[:4] == pack("!HH", 0x4500, len(udp)+20)
    assert ip[6:10] == bytes.fromhex("40004011")
    assert ip[12:] == IP[side] + IP[1-side]
    assert unpack("!HHH", udp[:6]) == (PORT[side], PORT[1-side], len(udp))
    assert udp[6:8] != bytes(2)
    assert checksum(ip[12:] + b"\x00\x11" + udp[4:6] + udp) == 0
    assert udp[8:-16] == b"\x01\x08" + (b"" if side else marker)
    tail = udp[-16:]
    assert all(tail[n] ^ tail[n+4] == 255 for n in (*range(4), *range(8, 12)))
    return tail[:4] + tail[8:12]


def _symbols(bits):
    # For a full-speed pair the low-idle line in this helper is D−.
    return [a | (b << 1) for a, b in usb.symbols(bits)]


def _expand(syms):
    return bytes(x for symbol in syms for x in [symbol]*4)


def _data(report, fault, pid="DATA0"):
    if fault == "usb_silence":
        return b""
    if fault == "usb_nak":
        return _expand(_symbols(usb.handshake("NAK")))
    if fault == "usb_short":
        report = report[:-1]
    if fault == "usb_long":
        report += b"!"
    if fault == "usb_toggle":
        pid = "DATA1" if pid == "DATA0" else "DATA0"
    bits = usb.data(pid, report)
    if fault == "usb_crc":
        bits[-1] ^= 1
    wave = _symbols(bits)
    if fault == "usb_sync":
        wave[4] ^= 3
    if fault == "usb_se1":
        wave[wave.index(1, 16)] = 3  # D− alone is unchanged
    if fault == "usb_eop":
        wave[-3] = 2
    if fault == "usb_stuff":
        offset = next(k for k in range(7, len(wave)-3) if len(set(wave[k-7:k])) == 1)
        wave[offset:-3] = [x ^ 3 for x in wave[offset:-3]]
    return _expand(wave)


def _handshake(fault):
    if fault == "no_ack":
        return b""
    wave = _symbols(usb.handshake("NAK" if fault == "nak" else "ACK"))
    if fault == "ack_sync":
        wave[6] ^= 3
    if fault == "ack_se1":
        wave[0] = 3
    if fault == "ack_eop":
        wave[-2] = 2
    if fault == "ack_j":
        wave[-1] = 1
    return _expand(wave)


def packet(levels):
    """Check every bit cell, unstuff, require SYNC and the full EOP."""
    assert len(levels) % 4 == 0
    syms = levels[::4]
    assert _expand(syms) == bytes(levels)
    bits = usb.packet_bits([(x & 1, x >> 1) for x in syms])
    assert bits and len(bits) % 8 == 0 and list(syms) == _symbols(bits)
    raw = bytes(sum(b << i for i, b in enumerate(bits[p:p+8])) for p in range(0, len(bits), 8))
    for name in ("IN", "OUT"):
        if bits == usb.token(name, 11, 1):
            return name, raw, None
    for name in ("ACK", "NAK"):
        if bits == usb.handshake(name):
            return name, raw, None
    data = usb.unpack_data(bits)
    assert data, raw.hex()
    return data[0], raw, data[1]


def _ether_samples(wire, count, cfg):
    """Return falling then rising RD levels, including an independent phase."""
    first = 4.7 + (cfg.phase % 24)*(500/48/24)  # ns after nominal start
    bit = 100 / (1 + cfg.ppm * 1e-6)
    source = iter(edges(wire, start=first, ppm=cfg.ppm, jitter=cfg.jitter, seed=cfg.phase+10))
    edge, level = next(source), 0
    levels = bytearray()
    for i in range(-1, 2*count-1):
        t = i * (500/48)
        while edge and edge[0] <= t:
            level = edge[1]
            edge = next(source, None)
        levels.append(level)
    assert edge is None and level == 0
    stop = ceil((first + (len(wire)+8)*8*bit)*48/1000)
    return levels, first, bit, stop


def _sample_receiver(samples, first, bit, length):
    """Digital independent readback at the quarter points of the reply bits."""
    raw = bytearray(length+8)
    for i in range(8*len(raw)):
        a, b = (samples[1+round((first+(i+offset)*bit)*48/500)] for offset in (.25, .75))
        assert a ^ b == 1
        raw[i//8] |= b << (i % 8)
    assert raw[:8] == b"\x55"*7 + b"\xd5"
    return bytes(raw[8:])


class Peers:
    """React only to observed transitions. No access to a chip or its state."""
    def __init__(self, request, reply, options=Options(), *, service=None, series=False,
                 toggle=0, launch=True):
        assert len(request) == len(reply) == 8 and options.fault in ("", *FAULTS)
        assert options.gap_in >= 8 and options.gap_ack >= 8 and options.gap_net >= 461
        self.cfg, self.request, self.reply, self.service = options, request, reply, service
        self.series, self.toggle, self.pid = series, toggle, "DATA%d" % toggle
        self.launch = launch
        self.trace, self.usb = bytearray(), []
        self.tx = self.rx = None
        self.packet, self.burst = [], []
        self.usb_drive, self.wire = {}, None
        self.ether = b""
        self.at = 0
        self.count = self.age = 0
        self.overlap = []

    def _schedule(self, start, levels, kind):
        if not levels:
            return
        assert not any(n in self.usb_drive for n in range(start, start+len(levels)))
        self.usb_drive.update(enumerate(levels, start))
        try:
            name, raw, _ = packet(levels)
        except AssertionError:
            assert self.cfg.fault
            name, raw = "damaged " + kind, b""
        self.usb.append(dict(driver="peer", packet=name, start=start, k=start,
                             stop=start+len(levels), bytes=raw.hex()))

    def _end_host(self, t):
        start, lead = t-len(self.packet), self.packet.index(1)
        assert 0 <= lead <= 4 and self.packet[:lead] == [2] * lead, (t, lead)
        name, raw, report = packet(self.packet[lead:])
        expected = ("IN", "ACK", "OUT", self.pid)[self.count]
        assert name == expected, (t, expected, name)
        item = dict(driver="chip", packet=name, start=start, k=start+lead, stop=t, bytes=raw.hex())
        if name == "IN":
            self.usb.append(item)
            self._schedule(t-4+self.cfg.gap_in, _data(self.request, self.cfg.fault, self.pid), "DATA")
        else:
            if name in ("ACK", self.pid):
                gap = item["k"] - (self.usb[-1]["stop"]-4)
                assert 8 <= gap <= 30, (name, gap)
            self.usb.append(item)
            if name == self.pid:
                assert report == self.reply
                self._schedule(t-4+self.cfg.gap_ack, _handshake(self.cfg.fault), "ACK")
        self.count += 1
        self.packet.clear()

    def _end_tx(self, t):
        assert self.tx is None
        if self.series:
            assert self.burst[0] == 0  # direction write one clock before PULL
        wire = frame(sample_frame(self.burst[int(self.series):]))
        observed = network(wire, marker=SERIES_MARKER if self.series else TX_MARKER)
        assert observed == self.request
        self.tx = dict(start=t-len(self.burst), stop=t, bytes=wire.hex())
        self.burst.clear()
        if self.cfg.fault == "net_silence":
            return
        if self.service:
            self.wire = self.service(wire[:-4])
        elif self.cfg.fault == "reflect":
            self.wire = wire
        else:
            self.wire = reply_frame(self.reply, self.cfg.fault)
        self.at = t + self.cfg.gap_net
        self.ether, self.first, self.bit, horizon = _ether_samples(self.wire, 4200, self.cfg)
        self.rx = dict(start=self.at, stop=self.at+horizon, bytes=self.wire.hex())

    def step(self, out, oe):
        """One cycle, after observing outputs and before applying the next inputs."""
        t = self.age
        self.age += 1
        assert not oe & ~0x3C
        assert oe & 12 in (0, 12) and oe & 48 in (0, 48)
        if oe & 12:
            assert t not in self.usb_drive, "USB pair driven from both ends"
            self.packet.append(out >> 2 & 3)
        elif self.packet:
            self._end_host(t)
        if oe & 48:
            self.burst.append(out >> 4 & 3)
        elif self.burst:
            self._end_tx(t)
        if oe & 60 == 60:
            if not self.overlap or self.overlap[-1][1] != t:
                self.overlap.append([t, t])
            self.overlap[-1][1] += 1
        pair = (out >> 2 & 3) if oe & 12 else self.usb_drive.get(t, 2)
        base = (pair << 2) | (out & oe & 48) | int(self.launch and t < 4)
        i = 2*(t-self.at)
        mid, pads = base, base
        if 0 <= i < len(self.ether):
            mid |= self.ether[i] << 6
            pads |= self.ether[i+1] << 6
        self.trace.extend((mid, pads, out, oe, int(t in self.usb_drive)))
        return mid, pads

    def finish(self, irq, *, late_in=False, late_ack=False):
        fault = self.cfg.fault
        assert not self.packet and not self.burst
        count = 1 if late_in or fault in IN_FAULTS else 2 if fault in RX_FAULTS else 4
        assert self.count == count, (self.count, count, irq)
        completed = count == 4 and fault not in ACK_FAULTS and not late_ack
        # A single SPI upload can cover several turns. Only the last
        # interval has an externally read status register.
        if irq is not None:
            assert bool(irq & 2) == (bool(self.toggle) ^ completed), (fault, hex(irq))
            if completed:
                assert not irq & 64
        assert bool(self.tx) == (count >= 2)
        assert bool(self.overlap) == (count >= 2 and not self.series)
        if self.rx:
            trace = self.trace[5*self.at:]
            samples = [((trace[n+j] >> 6) & 1) for n in range(0, len(trace), 5) for j in (0, 1)]
            got = _sample_receiver(samples, self.first, self.bit, len(self.wire))
            assert got == self.wire
            assert (crc32(got) == 0x2144DF1C) == (fault not in ("fcs", "fcs_only"))
            if fault == "fcs_only":
                assert network(frame(got[:-4]), returning=True) == self.reply
            if fault in ("balanced", "balanced_tail"):
                assert checksum(got[14:34]) == 0
                pseudo = got[26:34] + b"\x00\x11" + got[38:40]
                assert checksum(pseudo + got[34:-4]) == 0 and got[40:42] != bytes(2)
                n = 44 if fault == "balanced" else 52
                assert any(got[k] ^ got[k+4] != 255 for k in range(n, n+4))
            if fault not in RX_FAULTS:
                assert network(got, returning=True) == self.reply
        assert not self.usb_drive or max(self.usb_drive) < self.age
        return dict(request=self.request.hex(), reply=self.reply.hex(), fault=fault or None,
                    clocks=self.age, usb=self.usb, tx=self.tx, rx=self.rx, overlap=self.overlap,
                    completed=completed, irq=irq, pins_sha256=sha256(self.trace).hexdigest())

    def changes(self):
        previous = None
        for i in range(0, len(self.trace), 5):
            pins = self.trace[i:i+5]
            if previous != pins:
                yield [i//5, *pins]
                previous = pins
