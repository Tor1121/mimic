# SPDX-License-Identifier: Apache-2.0
"""One set of wire peers and clocks for simulation, RTL and routed gates."""
from dataclasses import dataclass
from hashlib import sha256
from math import ceil
from pathlib import Path

from eth_10base_t import edges, frame
from experiments.design2.ethernet48.line48 import sample_frame
from mimic import peers_usb as usb, regs
from links import GO, RD, TD, TX_PAIR, Links
from live48 import DM, DP, PAIR
from wire_ipv4 import checksum, echo


EXAMPLES = Path(regs.__file__).resolve().parents[1] / "examples"
PERIOD = 20834   # ps, nearest even duration to one 48 MHz cycle
HALF = PERIOD // 2
MODES = ("usb", "ethernet", "both", "bad_usb", "bad_ethernet", "bad_ack")


@dataclass(frozen=True)
class Case:
    phase: int = 0
    addr: int = 44
    ep: int = 1
    payload: bytes = b"\x00\x00\x04\x00\x00\x00\x00\x00"
    toggle: int = 0
    receive_size: int = 65       # including the FCS
    send_size: int = 98          # before the FCS
    usb_ppm: int = 0
    ethernet_ppm: int = 100
    jitter: float = 5.0          # ns of receive-edge displacement
    short: bool = False          # retain the first, less compact, test variant
    usb_phase: float = 0.0       # fractional input clock before rounding
    usb_jitter: float = 0.0      # in clocks


def _checksum_ok(body):
    length = int.from_bytes(body[16:18], "big")
    return checksum(body[14:34]) == checksum(body[34:length+14]) == 0


def _bursts(trace):
    """Time spans are zero-based and exclude their last clock."""
    start = None
    for n, sample in enumerate(trace):
        if sample & 4:
            if start is None:
                start = n
        elif start is not None:
            yield start, n
            start = None
    assert start is None


def _same(got, want, peer):
    if got != want:
        at = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
        raise AssertionError("%s first moved at clock %d" % (peer, at))


@dataclass
class Observation:
    mode: str
    usb_wire: bytes
    eth_wire: bytes
    received: object
    timings: tuple
    spans: list
    tx_span: tuple
    overlap: int
    tx_words: int

    def record(self):
        """Compact receipt for a run after wire and payload comparisons."""
        data, good = self.received if self.received is not None else (b"", None)
        return {
            "mode": self.mode,
            "clocks": len(self.usb_wire),
            "USB_enable": self.spans,
            "USB_turnaround_bits": [round(t, 6) for t in self.timings],
            "USB_output_sha256": sha256(self.usb_wire).hexdigest(),
            "TX_enable": self.tx_span,
            "TX_words": self.tx_words,
            "TX_output_sha256": sha256(self.eth_wire).hexdigest(),
            "RX_bytes_including_FCS": len(data),
            "RX_good": good,
            "RX_sha256": sha256(data).hexdigest() if data else None,
            "concurrent_drive_clocks": self.overlap,
        }


class Traffic:
    def __init__(self, mode, case=Case()):
        assert mode in MODES
        self.case, self.mode = case, mode
        self.tx = echo(11, case.send_size, reply=True)
        self.rx = frame(echo(12, case.receive_size - 4))
        assert len(self.tx) == case.send_size and len(self.rx) == case.receive_size
        assert _checksum_ok(self.tx) and _checksum_ok(self.rx[:-4])
        if mode == "bad_ethernet":
            # Change one payload bit, keeping the original FCS.
            self.rx = self.rx[:42] + bytes([self.rx[42] ^ 1]) + self.rx[43:]
        self.have_net = mode != "usb"
        self.have_usb = mode != "ethernet"
        # The independent sender starts in the first microsecond.
        start = 504.7 + (case.phase % 24) * (500 / 48 / 24)
        bit = 100 / (1 + case.ethernet_ppm / 1e6)
        self.events = []
        self.rx_nominal_ps = [round((start + n*bit)*1000)
                              for n in (0, 64, 64+(len(self.rx)-4)*8, 64+len(self.rx)*8)]
        if self.have_net:
            for ns, level in edges(self.rx, start=start, ppm=case.ethernet_ppm,
                                   jitter=case.jitter, seed=case.phase + 172):
                ps = round(1000*ns)
                # Do not put a digital transition exactly on a sample.
                self.events.append((ps + (ps % HALF == 0), level))
        # Exclude preamble, FCS and any ambiguous boundary clocks.
        self.rx_begin = ceil((start + 64*bit + case.jitter)*1000 / PERIOD) + 1
        self.rx_end = int((start + (64 + (len(self.rx) - 4)*8)*bit - case.jitter)*1000 / PERIOD)
        self.cycles = max(self.rx_end + 420, ceil((len(self.tx) + 12)*8*4.8) + 120)
        self.offset = 382 + case.phase
        self.peer = usb.Host(self.script, 4 / (1 + case.usb_ppm / 1e6), 4,
                             jitter=case.usb_jitter, seed=case.phase + 391)
        self.usb_wire, self.eth_wire = bytearray(), bytearray()
        self.responses = []

    def load(self, host):
        c = self.case
        return Links(host, EXAMPLES, c.addr, c.ep, c.payload, c.toggle, self.tx, short=c.short)

    def script(self, h):
        c = self.case
        token = usb.token("IN", c.addr, c.ep)
        h.t += c.usb_phase
        yield from h.idle(4)
        if self.mode == "bad_usb":
            token[-1] ^= 1
            yield from h.send(token)
            assert (yield from h.receive()) is None
            return
        yield from h.send(token)
        data = yield from h.receive()
        assert usb.unpack_data(data) == ("DATA%d" % c.toggle, c.payload)
        self.responses.append(data)
        h.t += c.usb_phase
        yield from h.idle(3)
        ack = usb.handshake("ACK")
        if self.mode == "bad_ack":
            ack[5] ^= 1
        yield from h.send(ack)
        yield from h.idle(4)
        yield from h.send(token)
        nak = yield from h.receive()
        assert nak == usb.handshake("NAK")
        self.responses.append(nak)
        yield from h.idle(4)

    def pads(self, out, oe):
        """One sample after an output clock and before the next input clock."""
        n = len(self.usb_wire)
        assert not oe & ~(PAIR | TX_PAIR)
        assert oe & PAIR in (0, PAIR) and oe & TX_PAIR in (0, TX_PAIR)
        # Keep both levels even while released, plus one bit for the pair enable.
        self.usb_wire.append((out >> DM & 3) | (4 if oe & PAIR else 0))
        self.eth_wire.append((out >> TD & 3) | (4 if oe & TX_PAIR else 0))
        sample = (out >> DM & 1, out >> DP & 1) if oe & PAIR else None
        host = self.peer.clock(sample) if n >= self.offset and self.have_usb else (0, 1)
        if sample is not None:
            assert host == (0, 1)
        low, high = sample or host
        assert not (low and high)
        launch = self.have_net and 12 <= n < 20
        return (low << DM) | (high << DP) | (launch << GO)

    def check(self, links):
        c = self.case
        assert len(self.usb_wire) == len(self.eth_wire) == self.cycles
        spans = list(_bursts(self.usb_wire))
        tx = list(_bursts(self.eth_wire))
        rx = links.read()
        assert links.read() is None
        tim = tuple(self.peer.turnaround)
        if self.have_usb:
            assert self.peer.done and not self.peer.babble
        answered = self.have_usb and self.mode != "bad_usb"
        assert len(tim) == len(spans) == len(self.responses) == (2 if answered else 0)
        assert all(2 <= t <= 7.5 for t in tim)
        assert links.usb.acknowledged() == (answered and self.mode != "bad_ack")
        assert bool(links.host.bus.read(regs.IRQ) & (1 << 6)) == (not answered)
        for (begin, end), bits in zip(spans, self.responses):
            # Check every clock including idle J while first enabled.
            levels = [m + 2*p for m, p in usb.symbols(bits) for _ in range(4)]
            assert list(self.usb_wire[begin:end]) == [6, 6] + [4 | v for v in levels]
        overlap = 0
        if self.have_net:
            assert rx == (self.rx, self.mode != "bad_ethernet")
            assert links.host.stream_left() == (0, False)
            assert links.host.rx_empty(0)
            [(start, stop)] = tx
            tx_levels = [v & 3 for v in self.eth_wire[start:stop]]
            lead = 1 if c.short else 7
            assert tx_levels[:lead] == [0]*lead
            assert sample_frame(tx_levels[lead-1:]) == self.tx
            if not c.short:
                assert links.solo.sent()
                assert links.tx_words == (len(self.tx) + 13)//2
            assert not links.host.bus.read(regs.FDEBUG) & ((1 << regs.FDEBUG_RXSTALL_LSB)
                                                           | (8 << regs.FDEBUG_TXSTALL_LSB))
            # Every USB drive clock must be within both Ethernet bodies.
            first = max(self.rx_begin, start + lead + ceil(64*4.8))
            last = min(self.rx_end, start + lead + int((8 + c.send_size)*8*4.8))
            for begin, end in spans:
                assert first <= begin < end <= last
                overlap += end - begin
        else:
            assert rx is None and not tx
        return Observation(self.mode, bytes(self.usb_wire), bytes(self.eth_wire), rx, tim,
                           spans, tx[0] if tx else (), overlap, links.tx_words)


def compare(group):
    """Single-peer references, then an error on each bus separately."""
    usb_ref, net_ref = group["usb"], group["ethernet"]
    for mode in ("both", "bad_usb", "bad_ethernet", "bad_ack"):
        obs = group[mode]
        _same(obs.eth_wire, net_ref.eth_wire, "Ethernet")
        if mode != "bad_ethernet":
            assert obs.received == net_ref.received
        if mode != "bad_usb":
            _same(obs.usb_wire, usb_ref.usb_wire, "USB")
            assert obs.timings == usb_ref.timings
        assert bool(obs.overlap) == (mode != "bad_usb")
    # Controls keep every edge of a response, delayed one clock.
    for line in ("usb_wire", "eth_wire"):
        obs = getattr(group["both"], line)
        try:
            _same(obs[:1] + obs[:-1], obs, line)
        except AssertionError:
            continue
        raise AssertionError("a one-clock shift of %s escaped" % line)
