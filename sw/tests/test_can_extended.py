"""Classical CAN 2.0 part B, sections 3.1.1, 3.2 and 5. Check the
actual bus against a separately serialized, stuffed frame, including SOF."""
import pytest

import sigrok
from mimic import peers_can as can
from mimic.asm import assemble
from mimic.drivers.can_extended import ExtendedNode
from test_can import BIT, TXD, RXD, Bus, AckOnlyFor, run
from util import EXAMPLES

PROGS = {}
for name in ("can", "can_extended"):
    PROGS.update(assemble((EXAMPLES / (name + ".pio")).read_text()))


def node(peer):
    b = Bus(peer)
    n = ExtendedNode(b.sim.host, PROGS, TXD, RXD, bitrate=1e6)
    b.sim.run(12 * BIT)
    return b, n


def frame(ident, data, remote=False, corrupt=False):
    bits = can.msb_first(ident, 29)
    header = [0] + bits[:11] + [1, 1] + bits[11:] + [int(remote), 0, 0]
    body = header + can.msb_first(len(data), 4) + can.msb_first(int.from_bytes(data, "big"), len(data) * 8)
    crc = can.crc15(body) ^ int(corrupt)
    return can.stuff(body + can.msb_first(crc, 15)) + [1] * 10, crc


def transmit(ident, data, remote=False, ack=True):
    levels, crc = frame(ident, data, remote)
    b, n = node(AckOnlyFor(len(levels) - 9, 0, int(ack)))
    n.send(ident, data, remote)
    assert run(b, n, 200 * BIT) == []
    ours = [x for x, _ in b.seen]
    at = ours.index(0)
    assert ours[at:at + BIT * len(levels)] == [v for v in levels for _ in range(BIT)]
    assert n.tx.acked == [ack] and n.own == 1 and n.bad == 0
    return b, crc


@pytest.mark.parametrize("length", range(9))
def test_send(length):
    transmit([0, 0x1FFFFFFF, 0x1234567][length % 3], b"\x00\xff\x55\x11"[:length].ljust(length, b"\xff"))


def test_remote_and_no_self_ack():
    transmit(0x101, b"", remote=True, ack=False)


def test_mixed_back_to_back_with_crc_fault():
    b, n = node(can.Node(BIT))
    expected = []
    for length in range(9):
        ident = [0, 0x1FFFFFFF, 0x1ABCD, 0x123][length % 4]
        data = bytes(range(length))
        b.node.send_levels(can.frame29(ident, data))
        expected.append((ident, data, False, True))
        b.node.send(0x123, b"a")
        expected.append((0x123, b"a", False, False))
    b.node.send_levels(frame(0x30000, b"fault", corrupt=True)[0])
    b.node.send_levels(frame(0x123, b"", remote=True)[0])
    assert run(b, n, 3500 * BIT) == expected + [(0x123, b"", True, True)]
    assert b.node.acked == [True] * 18 + [False, True]
    assert n.bad == 1 and not n.own


@pytest.mark.parametrize("winner", ["SRR", "IDE", "EID"])
def test_arbitration_loss_and_retry(winner):
    b, n = node(can.Node(BIT))
    base = 0x123
    ours = (base << 18) | 0x10001
    b.node.send(base, b"first")
    b.sim.run(20 * BIT)
    if winner == "EID":
        b.node.send_levels(can.frame29(ours - 1, b"x"))
        other = (ours - 1, b"x", False, True)
    else:
        other = (base, b"" if winner == "IDE" else b"x", winner == "IDE", False)
        b.node.send(*other[:3])
    n.send(ours, b"retry")
    assert run(b, n, 500 * BIT) == [(base, b"first", False, False), other]
    assert b.node.acked == [True, True] and n.tx.lost == 1 and n.own == 1
    # The standard-only peer cannot ACK the retry. Inspect its wire image.
    ours_low = [o for o, _ in b.seen]
    last_ack = max(i for i, (_, v) in enumerate(b.seen) if not v)
    at = ours_low.index(0, last_ack + BIT * 10)
    expected = can.frame29(ours, b"retry")
    assert ours_low[at:at + len(expected) * BIT:BIT] == expected


@pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
def test_sigrok_both_directions():
    ident, data = 0x1234567, b"\x00\xff\x55"
    tx, crc = transmit(ident, data)
    rx, n = node(can.Node(BIT))
    rx.node.send_levels(can.frame29(ident, data))
    assert run(rx, n, BIT * 200) == [(ident, data, False, True)]
    for bus in (tx, rx):
        out = sigrok.decode([a & b for a, b in bus.seen], 24_000_000,
                            "can:can_rx=0:nominal_bitrate=1000000", "can=fields", channels=1, idle=1, lead=400)
        assert "Full Identifier: %d (0x%x)" % (ident, ident) in out
        assert "CRC-15 sequence: 0x%04x" % crc in out and "ACK slot: ACK" in out
        assert [v for v in out if v.startswith("Data byte")] == [
            "Data byte %d: 0x%02x" % (i, v) for i, v in enumerate(data)]


def test_ack_one_bit_at_each_clock_phase():
    # CAN 2.0B 3.1.1. The receiver overrides just the ACK slot. A
    # transmitter sampling at 75% must see it even with 10 clocks of
    # round-trip propagation. Unrelated inputs happen to be low.
    class LowPads(Bus):
        def pads(self):
            return super().pads() & ((1 << TXD) | (1 << RXD))

    for extended in (False, True):
        ident = 0x1234567 if extended else 0x123
        data = b"\x55\xff"
        levels = frame(ident, data)[0] if extended else can.frame(ident, data)
        for phase in range(BIT // 8):
            b = LowPads(can.Node(BIT))
            n = ExtendedNode(b.sim.host, PROGS, TXD, RXD, bitrate=1e6)
            b.sim.run(12 * BIT + phase)
            b.node.send_levels(levels)
            assert run(b, n, 160 * BIT) == [(ident, data, False, extended)]
            ours, theirs = zip(*b.seen)
            slot = theirs.index(0) + (len(levels) - 9) * BIT
            first = ours.index(0)
            assert first >= slot
            assert ours.count(0) == BIT and not any(ours[first:first + BIT])
            assert ours[slot + 3 * BIT // 4 - 10] == 0


def test_recessive_reserved_bit_is_not_part_of_dlc():
    # CAN 2.0B 3.1.1 requires receivers to accept either reserved-bit
    # value. Recompute the CRC and bit stuffing after changing r0.
    body = can.fields(0x123, b"\x55")
    body[14] = 1
    levels = can.stuff(body + can.msb_first(can.crc15(body), 15)) + [1] * 10
    b, n = node(can.Node(BIT))
    b.node.send_levels(levels)
    assert run(b, n, 120 * BIT) == [(0x123, b"\x55", False, False)]
    assert b.node.acked == [True]
