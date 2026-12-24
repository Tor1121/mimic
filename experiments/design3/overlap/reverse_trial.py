# SPDX-License-Identifier: Apache-2.0
"""Change the live Ethernet payload after setup and read it over USB."""
from hashlib import sha256

from eth_10base_t import edges, frame
from mimic import peers_usb as usb, regs
from traffic import DM, DP, HALF, PAIR, _bursts


BAD_FRAME = ("fcs", "payload", "short", "long", "minus_one", "plus_one")
DEFAULT = bytes.fromhex("000004007fffffc0")


class ReverseTrial:
    """Input traces created after loading the chip. No report in setup."""
    cycles = 5900
    reply_count = 4

    def __init__(self, report=DEFAULT, *, mode="good", addr=44, ep=1, toggle=0,
                 phase=0, ppm=100, jitter=5.0, ack_gap=3, bad_symbol=None, format="raw", raw=None,
                 usb_phase=0.0, usb_jitter=0.0, usb_ppm=0, wait_for_report=0):
        assert mode in ("good", "ack", "none", "missing", "blocked") + BAD_FRAME
        self.ack_gap, self.bad_symbol = ack_gap, bad_symbol
        self.wait_for_report = wait_for_report
        self.cycles += wait_for_report
        assert len(report) == 8
        self.mode = mode
        self.addr, self.ep, self.toggle = addr, ep, toggle
        self.valid = mode in ("good", "ack", "missing")
        self.report = bytes(report)
        self.phase = phase
        self.offset = 370 + phase
        cut = None
        if raw is not None:
            # Already includes the FCS. An empty byte string leaves
            # the receive pad entirely to an external source.
            self.raw = bytes(raw)
        else:
            if format == "raw":
                # Experimental EtherType, 38 pad bytes and the eight live bytes.
                head = bytes.fromhex("02000000000102000000000288b5")
                body = head + bytes(range(38)) + self.report
            else:
                from experiments.design3.report.relay import _prefix
                assert format in ("udp", "udp_repeat")
                head = _prefix(b"MIMIC\x01\x0b\x01" if format == "udp_repeat" else b"")
                first, last = self.report[:4], self.report[4:]
                body = head + first + bytes(v ^ 255 for v in first) + last + bytes(v ^ 255 for v in last)
            raw = frame(body)
            assert len(raw) == (72 if format == "udp_repeat" else 64)
            if mode == "payload":
                raw = raw[:54] + bytes([raw[54] ^ 1]) + raw[55:]
            if mode == "fcs":
                raw = raw[:-1] + bytes([raw[-1] ^ 1])
            if mode == "short":
                raw = frame(body[:-1])
            if mode == "long":
                raw = frame(body + b"\x00")
            if mode == "minus_one":
                cut = len(raw)*8 - 1
            if mode == "plus_one":
                cut = len(raw)*8 + 1
                raw += b"\0"
            self.raw = b"" if mode == "none" else raw
        self.events = []
        if self.raw:
            start = 504.7 + (phase % 24) * (500/48/24)
            for ns, level in edges(raw, start=start, ppm=ppm, jitter=jitter,
                                   seed=phase+93, cut=cut):
                ps = round(ns*1000)
                self.events.append((ps + (ps % HALF == 0), level))
        self.wire = bytearray()
        self.responses = []
        self.usb_phase = usb_phase
        self.peer = usb.Host(self.script, 4/(1 + usb_ppm/1e6), 4,
                             jitter=usb_jitter, seed=phase+701)

    def script(self, h):
        nak = usb.handshake("NAK")
        token = usb.token("IN", self.addr, self.ep)

        def poll(request, wanted):
            h.t += self.usb_phase
            yield from h.send(request)
            packet = yield from h.receive()
            if wanted is None:
                assert packet is None, "answered a damaged or misaddressed token"
            elif wanted == "data":
                result = usb.unpack_data(packet)
                assert result == ("DATA%d" % self.toggle, self.report), result
                self.responses.append(("data", packet))
            else:
                assert packet == nak, packet
                self.responses.append(("nak", packet))

        def until(clock):
            delay = clock - self.offset - h.n
            assert delay > 0
            yield from h.idle((delay + 3)//4)

        yield from h.idle(4)
        yield from poll(token, "nak")               # Ethernet still arriving
        yield from until(3060)
        yield from poll(token, "nak")               # still converting
        yield from until(3920 + self.wait_for_report)
        yield from poll(usb.token("IN", self.addr ^ 1, self.ep), None)
        yield from h.idle(4)
        damaged = token.copy()
        damaged[-1] ^= 1
        yield from poll(damaged, None)              # bad USB CRC5
        yield from h.idle(4)
        yield from poll(token, "data" if self.valid else "nak")
        if self.mode == "missing":
            yield from h.idle(14)
        elif self.valid:
            yield from h.idle(self.ack_gap)
            h.t += self.usb_phase
            ack = usb.handshake("ACK")
            if self.bad_symbol is not None:
                symbols = usb.symbols(ack)
                index, replacement = self.bad_symbol
                assert symbols[index] != replacement
                symbols[index] = replacement
                yield from h._symbols(symbols)
            else:
                if self.mode == "ack":
                    ack[5] ^= 1
                yield from h.send(ack)
        yield from h.idle(4)
        yield from poll(token, "nak")               # consumed exactly once
        yield from h.idle(6)

    def pads(self, out, oe):
        n = len(self.wire)
        assert oe in (0, PAIR)
        self.wire.append((out >> DM & 3) | (4 if oe else 0))
        sample = (out >> DM & 1, out >> DP & 1) if oe else None
        host = self.peer.clock(sample) if n >= self.offset else (0, 1)
        if sample is not None:
            assert host == (0, 1)
        low, high = sample or host
        assert not (low and high) or (self.bad_symbol and not oe)
        return (low << DM) | (high << DP)

    def check_wire(self):
        assert len(self.wire) == self.cycles
        assert self.peer.done and not self.peer.babble
        spans = list(_bursts(self.wire))
        timings = tuple(self.peer.turnaround)
        assert len(spans) == len(self.responses) == len(timings) == self.reply_count
        assert all(2 <= t <= 7.5 for t in timings)
        for (start, end), (kind, packet) in zip(spans, self.responses):
            pairs = [4 + m + 2*p for m, p in usb.symbols(packet) for _ in range(4)]
            lead = 3 if kind == "data" else 2
            assert list(self.wire[start:end]) == [6]*lead + pairs
        return {
            "mode": self.mode, "clocks": len(self.wire),
            "Ethernet_frame_hex": self.raw.hex(),
            "USB_report_hex": self.report.hex() if self.valid else None,
            "USB_PID": "DATA%d" % self.toggle if self.valid else None,
            "USB_replies": [k for k, _ in self.responses],
            "USB_enable": spans, "USB_turnaround_bits": timings,
            "USB_output_sha256": sha256(self.wire).hexdigest(),
        }

    def check(self, port):
        result = self.check_wire()
        bus = port.host.bus
        ack = port.acknowledged()
        bad = port.rejected()
        assert ack == (self.mode == "good")
        assert bad == (self.mode in BAD_FRAME)
        assert not bus.read(regs.IRQ) & (1 | 4 | 8 | 64)
        assert port.host.tx_empty(1) and port.host.tx_empty(2)
        assert port.host.rx_empty(0) and port.host.rx_empty(1)
        assert not bus.read(regs.FDEBUG) & 0x0fff0fff
        result.update(rejected=bad, acknowledged=ack)
        return result
