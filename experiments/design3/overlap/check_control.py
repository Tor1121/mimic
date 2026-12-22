# SPDX-License-Identifier: Apache-2.0
"""Publication order, exact ACK end, and wrong-address controls."""
import pytest

from check_endpoint import Probe, packet_pairs
from live48 import PAIR, report_words
from mimic import peers_usb as usb, regs


def grant(p):
    p.port.queue(bytes(8), 0)
    p.send(packet_pairs(p.token))
    for _ in range(32):
        p.sim.run(1)
        if p.sim.model.pads_oe & PAIR:
            break
    else:
        pytest.fail("No device response")
    for _ in range(500):
        p.sim.run(1)
        if not p.sim.model.pads_oe & PAIR:
            break
    else:
        pytest.fail("Overlong device response")
    p.sim.run(8)


def test_late_j():
    p = Probe(44, 1)
    grant(p)
    ack = packet_pairs(usb.handshake("ACK"))
    p.send(ack[:-1] + [0, 2])
    p.sim.run(64)
    assert not p.port.acknowledged()


def test_acknowledgements():
    p = Probe(44, 1)
    ack = packet_pairs(usb.handshake("ACK"))
    for i, original in enumerate(ack):
        for other in range(4):
            if other == original:
                continue
            grant(p)
            bad = list(ack)
            bad[i] = other
            p.send(bad)
            p.sim.run(64)
            assert not p.port.acknowledged(), (i, original, other)
            # A malformed handshake may lack the SE0 needed to
            # release the first machine's discard loop.
            p.send([0, 0, 2])
            p.sim.run(32)
    grant(p)
    p.send(ack)
    p.sim.run(48)
    assert p.port.acknowledged()


def test_unpublished_report():
    p = Probe(44, 1)
    report = b"\xff" * 8
    words = report_words(report, 1)
    for count, word in enumerate(words, 1):
        p.sim.host.put(2, word)
        p.send(packet_pairs(p.token))
        p.expect(usb.handshake("NAK"))
        assert p.sim.host.tx_level(2) == count
    p.sim.bus.write(regs.IRQ_FORCE, 1 << 6)
    p.send(packet_pairs(p.token))
    p.expect(usb.data("DATA1", report))
    assert p.sim.host.tx_empty(2)


def test_other_packets():
    p = Probe(44, 1)
    report = b"\x04"*8
    p.port.queue(report, 0)
    for packet in [usb.token("OUT", 44, 1), usb.token("SETUP", 44, 0),
                   usb.token("IN", 44, 0), usb.token("IN", 45, 1),
                   usb.data("DATA1", bytes(8)), usb.handshake("ACK")]:
        p.send(packet_pairs(packet))
        p.expect(None)
    p.send(packet_pairs(p.token))
    p.expect(usb.data("DATA0", report))
