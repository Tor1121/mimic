"""Receive and reply to a full-size ping with the board clock held at 48 MHz."""
import random

import pytest

from mimic.peers_eth import Cable
from mimic.sim import Sim
from paced import Paced48
from send import bursts, decode
from test_eth_ping import PC_IP, PC_MAC, echo_request, eth_ping, sum16
from util import EXAMPLES


def test_answer_a_maximum_ping():
    line = Cable(sample_ns=500 / 48)

    def sample():
        return line.sample() << 6

    sim = Sim(pads=sample, mid=sample)
    tx = Paced48(sim.host, 4, rd=6, examples=EXAMPLES)
    assert tx.WITH_RX == 514
    request = echo_request(14, size=1472)
    assert len(request) == 1514
    tx.listen()
    line.send(request, bit_ns=100 / 1.0001, jitter=7)
    sim.run(1200)
    with pytest.raises(RuntimeError, match="overwrite"):
        tx.send(bytes(515))
    concurrent = random.Random(50).randbytes(514)
    start = len(sim.out)
    tx.send(concurrent)
    sim.run(61000)
    assert tx.sent()
    (_, wave), = bursts(sim, start)
    assert decode(wave) == concurrent
    with pytest.raises(RuntimeError, match="overwrite"):
        tx.send(bytes(515))
    received, good = tx.poll()
    assert good and received == request
    start = len(sim.out)
    tx.send(eth_ping.answer(received))
    with pytest.raises(RuntimeError, match="still owns"):
        tx.listen()
    sim.run(59000)
    assert tx.sent()
    (_, wave), = bursts(sim, start)
    reply = decode(wave)
    assert len(reply) == len(request)
    assert reply[:12] == PC_MAC + eth_ping.MAC
    assert reply[26:34] == eth_ping.IP + PC_IP
    assert sum16(reply[14:34]) == sum16(reply[34:]) == 0
    assert reply[34:36] == bytes(2) and reply[38:] == request[38:]
    tx.listen()
    line.send(bytes(60))
    sim.run(3600)
    assert tx.poll() == (bytes(60), True)


def test_loopback_over_spi():
    def cable():
        return (((sim.out[-1] & sim.oe[-1]) >> 4) & 1) << 6 if sim.out else 0

    sim = Sim(spi=True, pads=cable, mid=cable)
    tx = Paced48(sim.host, 4, rd=6, examples=EXAMPLES, pulse_ticks=None)
    tx.listen()
    start = len(sim.out)
    raw = random.Random(23).randbytes(514)
    assert tx.send(raw) == raw
    sim.run(20500)
    assert tx.sent() and tx.poll() == (raw, True)
    (_, wave), = bursts(sim, start)
    assert decode(wave) == raw
