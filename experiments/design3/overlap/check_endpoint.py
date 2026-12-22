# SPDX-License-Identifier: Apache-2.0
"""Digital USB endpoint tests, separate from the 10BASE-T trials."""
import pytest

from mimic import peers_usb as usb, regs
from mimic.sim import Sim
from live48 import Endpoint, DM, DP, PAIR, report_words, token_pairs


def packet_pairs(packet):
    """Use the independent peer. Its low-in-J pin is D- at full speed."""
    return [m + 2*p for m, p in usb.symbols(packet)]


def test_addresses():
    counts = [0, 0, 0]
    for address in range(128):
        for endpoint in range(16):
            pairs = packet_pairs(usb.token("IN", address, endpoint))[:-3]
            counts[len(pairs) - 32] += 1
            assert pairs == token_pairs(address, endpoint)
    assert counts == [1858, 185, 5]


def test_report_packing():
    for toggle in (0, 1):
        for b in range(256):
            raw = bytes([b] * 8)
            words = report_words(raw, toggle)
            packed = sum(word << (32*i) for i, word in enumerate(words))
            want = packet_pairs(usb.data("DATA%d" % toggle, raw))[:-3]
            assert len(words) <= 8 and 1 + (packed & 255) == len(want)
            assert [packed >> (8 + 2*i) & 3 for i in range(len(want))] == want
    for length in (0, 7, 9):
        with pytest.raises(ValueError):
            report_words(bytes(length), 0)
    with pytest.raises(ValueError):
        report_words(bytes(8), 2)


class Probe:
    """A resolved differential bus. Fail on a one-clock line error."""
    def __init__(self, address, endpoint, *, spi=False):
        self.drive = None
        self.sim = Sim(pads=self.pads, spi=spi)
        self.port = Endpoint(self.sim.host, address, endpoint)
        self.token = usb.token("IN", address, endpoint)
        self.sim.run(20)

    def pads(self):
        chip = self.sim.model
        enabled = chip.pads_oe & PAIR
        assert enabled in (0, PAIR)
        if enabled:
            assert self.drive is None
            return chip.pads_out & PAIR
        return (2 if self.drive is None else self.drive) << DM

    def send(self, pairs, clocks=4):
        for self.drive in pairs:
            self.sim.run(clocks)
        self.drive = None

    def expect(self, packet):
        start = len(self.sim.oe)
        self.sim.run(40 if packet is None else 64 + 4*len(usb.symbols(packet)))
        oe = self.sim.oe[start:]
        out = self.sim.out[start:]
        if packet is None:
            assert all(e == 0 for e in oe)
            return
        at = oe.index(PAIR)
        end = oe.index(0, at)
        assert all(e == PAIR for e in oe[at:end])
        assert all(e == 0 for e in oe[:at] + oe[end:])
        symbols = [s for s in packet_pairs(packet) for _ in range(4)]
        lead = (end - at) - len(symbols)
        assert lead == 2
        assert 8 <= at + lead + 4 <= 30
        assert [v >> DM & 3 for v in out[at:end]] == [2]*lead + symbols


@pytest.mark.parametrize("address,endpoint", [(0, 0), (44, 1), (127, 1), (63, 10), (125, 15), (126, 15)])
@pytest.mark.parametrize("toggle", [0, 1])
def test_exact_request_and_reply(address, endpoint, toggle):
    p = Probe(address, endpoint)
    report = bytes([0xff, 0, 0x7f, address, endpoint, 0x80, 0xfe, 0xff])
    p.port.queue(report, toggle)
    with pytest.raises(RuntimeError):
        p.port.queue(report, toggle)
    p.send(packet_pairs(p.token))
    p.expect(usb.data("DATA%d" % toggle, report))
    p.send(packet_pairs(p.token))
    p.expect(usb.handshake("NAK"))
    assert not p.port.acknowledged()
    assert p.sim.host.tx_empty(2)
    assert not (p.sim.bus.read(regs.FDEBUG) & 0xfff0fff)


@pytest.mark.parametrize("address,endpoint", [(44, 1), (127, 1), (125, 15)])
def test_every_pair_substitution(address, endpoint):
    p = Probe(address, endpoint)
    p.port.queue(bytes(8), 0)
    pairs = packet_pairs(p.token)
    for i, original in enumerate(pairs):
        for other in range(4):
            if other == original:
                continue
            bad = list(pairs)
            bad[i] = other
            p.send(bad)
            p.expect(None)
            p.sim.run(100)
    assert p.sim.bus.read(regs.IRQ) & 1 << 6
    p.send(pairs)
    p.expect(usb.data("DATA0", bytes(8)))
