"""A frame into the store at line rate, read back later through SPI."""
import random

import pytest

from eth_10base_t import edges, frame
from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.ethernet import StoreEthernet
from mimic.sim import Sim
from test_ethernet_rx import bursts, frame_in, pair
from util import EXAMPLES

TD, RD = 4, 6
RX = assemble((EXAMPLES / "ethernet_store_rx.pio").read_text())
TX = assemble((EXAMPLES / "ethernet_tx.pio").read_text())


def packet(size):
    header = bytes.fromhex("02004d696d63 02abcd123456 0800")
    return frame(header + random.Random(size).randbytes(size - len(header) - 4))


class Line:
    """Sample the wire every half clock, including during SPI transfers."""
    def __init__(self):
        self.t = 0
        self.level = 0
        self.events = iter(())
        self.next = None

    def send(self, raw, second=None, **how):
        assert self.next is None
        start = self.t + 503.7
        events = list(edges(raw, start=start, **how))
        if second is not None:
            # Exactly 96 bit times from the end of the FCS to the next preamble.
            events.extend(edges(second, start=start + (64 + 8 * len(raw) + 96) * 100))
        self.events = iter(events)
        self.next = next(self.events)
        return int((events[-1][0] - self.t) / 25) + 32

    def sample(self):
        if self.next and self.next[0] <= self.t:
            self.level = self.next[1]
            self.next = next(self.events, None)
        self.t += 12.5
        return self.level << RD


def bench(spi=True, pulse_log2=None):
    line = Line()
    sim = Sim(spi=spi, pads=line.sample, mid=line.sample)
    eth = StoreEthernet(sim.host, TX, RX, TD, RD, pulse_log2=pulse_log2)
    eth.listen()
    assert eth.poll_raw() is None
    return sim, line, eth


@pytest.mark.parametrize("size,ppm,jitter", [
    # Nominal timing and up to 3.5 ns of transmit jitter. Also stress
    # the receive pad with up to 12.5 ns of independent edge displacement.
    (64, 0, 0), (65, 0, 3.5), (1517, -100, 3.5), (1518, 100, 3.5),
    (1517, -100, 12.5), (1518, 100, 12.5),
])
def test_frame_over_spi(size, ppm, jitter):
    sim, line, eth = bench(pulse_log2=12)
    raw = packet(size)
    start = len(sim.out)
    sim.run(line.send(raw, ppm=ppm, jitter=jitter, seed=size))
    # No host access from before the preamble until well after the FCS.
    sim.run(10000)
    assert sim.host.stream_left(rx=True) == (759 - size // 2, size < 1518)
    assert sim.host.rx_empty(0)
    assert sim.bus.read(R.FDEBUG) & (1 << R.FDEBUG_RXSTALL_LSB) == 0
    pulses = bursts(pair(sim, start))
    assert pulses and all(b == [(1, 0)] * 4 for _, b in pulses)
    assert eth.poll_raw() == (raw, True)
    assert eth.poll_raw() is None
    assert not sim.host.stream_left(rx=True)[1]


@pytest.mark.parametrize("fault", ["bad_fcs", "cut", "too_long"])
def test_bad_frame_and_recovery(fault):
    sim, line, eth = bench()
    sim.host.store_write(761, [0xBEEF])       # first word beyond the reservation
    raw = packet(1519 if fault == "too_long" else 1518)
    cut = None
    if fault == "bad_fcs":
        raw = raw[:-1] + bytes([raw[-1] ^ 1])
    elif fault == "cut":
        cut = 137 * 8 + 3                    # last whole byte shares a word with three stray bits
    sim.run(line.send(raw, cut=cut))
    expected = raw[:137] if cut else raw[:1518]
    assert eth.poll_raw() == (expected, False)
    assert sim.host.store_read(761, 1) == [0xBEEF]
    assert sim.host.rx_empty(0)
    assert not sim.host.stream_left(rx=True)[1]
    eth.listen()
    assert eth.poll() is None
    follow = packet(65)
    sim.run(line.send(follow))
    assert eth.poll_raw() == (follow, True)


def test_minimum_gap_keeps_the_first_until_read():
    sim, line, eth = bench()
    first, second = packet(1518), packet(65)
    sim.run(line.send(first, second))
    assert eth.poll_raw() == (first, True)
    eth.listen()
    assert eth.poll_raw() is None
    sim.run(line.send(second))
    assert eth.poll_raw() == (second, True)


def test_cancel_during_a_frame_and_rearm():
    sim, line, eth = bench(spi=False)
    duration = line.send(packet(1518))
    sim.run(1000)
    assert eth.poll_raw() is None
    eth.stop_listening()
    assert not sim.host.stream_left(rx=True)[1]
    eth.listen()                             # the old frame is still on the wire
    sim.run(duration)
    assert eth.poll_raw() is None
    raw = packet(64)
    sim.run(line.send(raw))
    assert eth.poll_raw() == (raw, True)


def test_arp_and_ping_from_store():
    from test_eth_ping import PC_IP, PC_MAC, arp_request, echo_request, eth_ping, sum16

    sim, line, eth = bench()

    def exchange(request):
        sim.run(line.send(frame(request), jitter=3.5))
        data, good = eth.poll()
        assert good and data == request
        start = len(sim.out)
        eth.send(eth_ping.answer(data))
        eth.listen()
        sim.run(5000)
        assert eth.sent()
        (_, burst), = bursts(pair(sim, start))
        wire = frame_in(burst)
        assert wire[:8] == b"\x55" * 7 + b"\xd5"
        reply = wire[8:-4]
        assert wire[8:] == frame(reply)
        assert reply[:12] == PC_MAC + eth_ping.MAC
        return reply

    arp = exchange(arp_request(eth_ping.IP))
    assert arp[12:22] == bytes.fromhex("0806 0001 0800 0604 0002")
    assert arp[22:42] == eth_ping.MAC + eth_ping.IP + PC_MAC + PC_IP
    ping = echo_request(17)
    pong = exchange(ping)
    assert pong[12:14] == b"\x08\x00" and pong[23] == 1
    assert pong[26:34] == eth_ping.IP + PC_IP and sum16(pong[14:34]) == 0
    assert pong[34:36] == b"\x00\x00" and sum16(pong[34:]) == 0
    assert pong[38:] == ping[38:]


def test_tight_polling_and_the_chips_crc_verdict():
    sim, line, eth = bench(spi=False)
    raw = packet(98)
    for residue, good in [(0xC704DD7B, True), (0xC704DD7A, False)]:
        # Identical bytes, different CRC unit comparison. A verdict
        # calculated on the host instead would miss the change.
        sim.host.crc_config(0, 32, 0x04C11DB7, residue=residue, init_ones=True, send_inverted=True)
        duration = line.send(raw)
        for _ in range(duration):
            result = eth.poll_raw()
            if result is not None:
                break
        assert result == (raw, good)
        eth.listen()


def test_oversize_frame_is_not_finished_while_the_line_is_busy():
    # The store fills after 1518 octets. The sender is still on the
    # pair, so the host must not see completion and start a reply yet.
    sim, line, eth = bench(spi=False)
    raw = packet(1600)
    duration = line.send(raw)
    sim.run(duration - 1000)   # about 30 octets still to come
    assert eth.poll_raw() is None
    sim.run(1000)
    assert eth.poll_raw() == (raw[:1518], False)
