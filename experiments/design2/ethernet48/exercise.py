"""Run on the model first, then replay the pad traffic on rxfast Verilog."""
import random

import pytest

from exchange import Exchange48
from line48 import sample_frame
from mimic.peers_eth import Cable
from mimic.sim import Sim
from test_eth_ping import PC_IP, PC_MAC, arp_request, echo_request, eth_ping, sum16
from util import EXAMPLES


TD, RD = 4, 6


def bursts(sim, start):
    levels = []
    for i in range(start, len(sim.oe)):
        mask = (sim.oe[i] >> TD) & 3
        assert mask in (0, 3)
        if mask:
            levels.append((sim.out[i] >> TD) & 3)
        elif levels:
            yield i - len(levels), levels
            levels = []
    assert not levels


def peer(spi=False, **kwargs):
    line = Cable(sample_ns=500 / 48)

    def sample():
        return line.sample() << RD

    sim = Sim(spi=spi, pads=sample, mid=sample)
    port = Exchange48(sim.host, EXAMPLES, TD, RD, **kwargs)
    return sim, line, port


def test_all_lengths_and_repeated_sends():
    sim, _, port = peer(pulse_ticks=None)
    assert port.TX_MAX == 117
    rng = random.Random(24)
    sim.host.store_write(port.WORDS - 1, [0xA986])
    sim.host.store_write(port.WORDS + port.TX_WORDS, [0x2365])
    start = len(sim.oe)
    frames = []
    for size in [0, 59, *range(60, 118)]:
        frame = rng.randbytes(size)
        frames.append(frame.ljust(60, b"\0"))
        assert port.send(frame) == frames[-1]
    with pytest.raises(ValueError):
        port.send(bytes(118))
    sim.run(5100)
    assert port.sent() and sim.host.stream_left() == (0, False)
    assert sim.host.store_read(port.WORDS - 1, 1) == [0xA986]
    assert sim.host.store_read(port.WORDS + port.TX_WORDS, 1) == [0x2365]
    seen = list(bursts(sim, start))
    assert [sample_frame(wave) for _, wave in seen] == frames
    for (at, wave), (nxt, _) in zip(seen, seen[1:]):
        assert nxt - at - len(wave) >= 461


@pytest.mark.parametrize("spi", [False, True])
def test_arp_then_ping(spi):
    sim, line, port = peer(spi)
    for request in (arp_request(eth_ping.IP), echo_request(49)):
        port.listen()
        line.send(request, bit_ns=100 / 1.0001, jitter=8)
        sim.run(5100)
        packet, good = port.poll()
        assert good and packet == request
        start = len(sim.oe)
        port.send(eth_ping.answer(packet))
        sim.run(5100)
        assert port.sent()
        wave, = [wave for _, wave in bursts(sim, start) if len(wave) > 5]
        reply = sample_frame(wave)
        assert reply[:12] == PC_MAC + eth_ping.MAC
        if request[12:14] == b"\x08\x06":
            assert reply[12:22] == bytes.fromhex("0806 0001 0800 0604 0002")
            assert reply[22:42] == eth_ping.MAC + eth_ping.IP + PC_MAC + PC_IP
        else:
            assert reply[26:34] == eth_ping.IP + PC_IP
            assert sum16(reply[14:34]) == sum16(reply[34:]) == 0
            assert reply[34:36] == bytes(2) and reply[38:] == request[38:]


def test_send_while_receiving_a_maximum_frame():
    sim, line, port = peer()
    rng = random.Random(48)
    rx, tx = rng.randbytes(1514), rng.randbytes(117)
    port.listen()
    line.send(rx, jitter=3.5)
    sim.run(1200)
    start = len(sim.oe)
    port.send(tx)
    sim.run(61000)
    _, wave = next(bursts(sim, start))
    assert sample_frame(wave) == tx
    assert port.sent() and port.poll() == (rx, True)


def test_digital_loopback():
    def sample():
        return ((sim.out[-1] & sim.oe[-1]) >> TD & 1) << RD if sim.out else 0

    sim = Sim(pads=sample, mid=sample)
    port = Exchange48(sim.host, EXAMPLES, TD, RD)
    for size in (60, 61, 62, 63, 64, 117):
        port.listen()
        frame = bytes(range(size))
        port.send(frame)
        sim.run(6000)
        assert port.sent() and port.poll() == (frame, True)


def test_link_pulses_and_start():
    sim, _, port = peer(pulse_ticks=1024)
    start = len(sim.oe)
    sim.run(4200)
    port.send(bytes(60))
    sim.run(5000)
    waves = list(bursts(sim, start))
    pulses = [at for at, wave in waves if wave == [1] * 5]
    assert len(pulses) >= 5 and pulses[1] - pulses[0] == 1033
    assert [sample_frame(w) for _, w in waves if len(w) != 5] == [bytes(60)]
