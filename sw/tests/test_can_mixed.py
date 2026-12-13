"""Mixed standard and extended identifiers through the same CAN pins."""
import random

import pytest

import sigrok
import test_can as t
from mimic import peers_can as can
from mimic.drivers.can import CanNode, CanTx
from mimic.drivers.can_mixed import programs


def node(other=None, bit=t.BIT, delay=0):
    bus = t.Bus(other or can.Node(bit, mixed=True), delay)
    dev = CanNode(bus.sim.host, t.PROGS, t.TXD, t.RXD, clk_hz=24e6, bitrate=24e6 / bit, mixed=True)
    bus.sim.run(10 * bit)
    return bus, dev


@pytest.mark.parametrize("ident,data", [(0, b""), (0x321, bytes(8)),
                                         (0x1ABCDEF0, bytes(range(8))), (0x1FFFFFFF, bytes([255] * 8))])
def test_transmit_29_bits_and_read_back(ident, data):
    wire = can.frame29(ident, data)
    ack = t.AckOnlyFor(len(wire) - 9, 0, 1)
    bus, dev = node(ack)
    assert len(CanTx.words(ident, data, extended=True)) <= 4
    dev.send(ident, data, extended=True)
    assert not t.run(bus, dev, t.BIT * 200)
    tx = [ours for ours, _ in bus.seen]
    start = tx.index(0)
    assert tx[start:start + t.BIT * len(wire)] == [b for b in wire for _ in range(t.BIT)]
    assert dev.rx.own == 1 and dev.rx.bad == 0 and dev.tx.acked == [True]


@pytest.mark.parametrize("off,delay", [(0, 0), (0.0025, 2), (-0.0025, 2)])
def test_mixed_traffic_at_1_mbit(off, delay):
    rng = random.Random(209)
    bus, dev = node(can.Node(t.BIT * (1 + off)), delay=delay)
    expected = []
    for n in range(9):
        data = bytes(rng.choice([0, 255, rng.randrange(256)]) for _ in range(n))
        for ext in (True, False):
            ident = 0x123 if n < 2 else rng.getrandbits(29 if ext else 11)
            bus.node.send_levels((can.frame29 if ext else can.frame)(ident, data))
            expected.append((ident, data, False, ext))
    got = t.run(bus, dev, t.BIT * 180 * len(expected))
    assert got == expected
    assert bus.node.acked == [True] * len(expected) and dev.rx.own == dev.rx.bad == 0


def test_bad_crc_and_a_remote_request():
    bus, dev = node()
    broken = can.unstuff(can.frame29(0x1F000FFF, bytes(8))[:-10])
    broken[-1] ^= 1
    bus.node.send_levels(can.stuff(broken) + [1] * 10)
    bus.node.send(0x456, b"", rtr=True)
    bus.node.send_levels(can.frame29(0, b"z"))
    assert t.run(bus, dev, 500 * t.BIT) == [(0x456, b"", True, False), (0, b"z", False, True)]
    assert bus.node.acked == [False, True, True]
    assert dev.rx.bad == 1


def test_ack_one_slot_for_an_extended_frame():
    wire = can.frame29(0x09B1D204, b"hello")
    bus, dev = node()
    bus.node.send_levels(wire)
    assert t.run(bus, dev, t.BIT * 180) == [(0x09B1D204, b"hello", False, True)]
    start = next(i for i, (_, theirs) in enumerate(bus.seen) if theirs == 0)
    slot = start + (len(wire) - 9) * t.BIT
    low = [i for i, (ours, _) in enumerate(bus.seen) if ours == 0]
    assert low and low == list(range(low[0], low[0] + t.BIT))
    assert slot - 2 <= low[0] <= slot + t.BIT // 4
    if sigrok.HAVE:
        levels = [ours & theirs for ours, theirs in bus.seen]
        decoded = sigrok.decode(levels, 24_000_000, "can:can_rx=0:nominal_bitrate=1000000",
                                "can=fields", channels=1, idle=1, lead=400)
        assert any("9b1d204" in msg.lower() for msg in decoded), decoded
        assert "ACK slot: ACK" in decoded


def test_the_format_machine_fits_and_has_a_free_link():
    p = programs()
    assert len(p["can_format"].instructions) == 20
    assert len(p["can_mixed_rx"].instructions) == 32
    bus = t.Bus(can.Node())
    with pytest.raises(ValueError):
        CanNode(bus.sim.host, t.PROGS, t.TXD, t.RXD, mixed=True, sms=(0, 1, 2))


def test_a_whole_extended_frame_fits_with_the_host_asleep():
    bus, dev = node()
    data = bytes(8)
    bus.node.send_levels(can.frame29(0x1FFFFFFF, data))
    bus.sim.run(200 * t.BIT)
    assert bus.node.acked == [True]
    assert dev.poll() == [(0x1FFFFFFF, data, False, True)]
    assert dev.poll() == []


def test_stuff_bits_on_the_format_and_length_boundaries():
    # Positions count from SOF at zero. Check that a stuff bit really
    # follows the named bit before sending each frame.
    cases = [(11, 0x260, 6), (12, 0x450, 7), (13, 0x418, 6), (14, 0x16C, 6),
             (18, 0x228, 0), (12, 0x143FD38B, 8), (13, 0xB1C15FE, 1),
             (14, 0x162E4435, 5), (15, 0xA27F7D4, 3), (31, 0x1A14491F, 8),
             (32, 0x1CF33CF8, 6), (38, 0x1FADC098, 0), (-1, 0x53157C5, 1)]
    bus, dev = node()
    expected = []
    for pos, ident, n in cases:
        ext = ident > 0x7FF
        wire = (can.frame29 if ext else can.frame)(ident, bytes(n))
        raw = can.unstuff(wire[:-10])
        idx = pos % len(raw)
        assert len(can.stuff(raw[:idx + 1])) == 2 + len(can.stuff(raw[:idx]))
        bus.node.send_levels(wire)
        expected.append((ident, bytes(n), False, ext))
    assert t.run(bus, dev, len(cases) * 170 * t.BIT) == expected
    assert bus.node.acked == [True] * len(cases)


@pytest.mark.parametrize("remote", [False, True])
def test_standard_wins_with_the_same_prefix(remote):
    # The first different bit is SRR for a data frame, IDE for a request.
    bus, dev = node()
    bus.node.send(0x100, b"start")
    bus.sim.run(20 * t.BIT)
    data = b"" if remote else b"winner"
    bus.node.send(0x355, data, rtr=remote)
    ours = (0x355 << 18) | 0x3456
    dev.send(ours, b"again", extended=True)
    assert t.run(bus, dev, 500 * t.BIT) == [(0x100, b"start", False, False),
                                          (0x355, data, remote, False)]
    assert dev.tx.lost == 1 and dev.tx.acked == [True]
    assert dev.rx.own == 1 and dev.rx.bad == 0
    assert bus.node.heard == [(ours, b"again", False)] and bus.node.errors == []


def test_arbitration_in_the_last_identifier_bit():
    bus, dev = node()
    bus.node.send(0, b"start")
    bus.sim.run(20 * t.BIT)
    bus.node.send_levels(can.frame29(0x1FFFFF00, b""))
    dev.send(0x1FFFFF01, rtr=True, extended=True)
    assert t.run(bus, dev, 500 * t.BIT) == [(0, b"start", False, False),
                                          (0x1FFFFF00, b"", False, True)]
    assert dev.tx.lost == 1 and dev.tx.acked == [True]
    assert bus.node.heard == [(0x1FFFFF01, b"", True)] and bus.node.errors == []


def test_a_bad_tail_does_not_lose_the_next_frame():
    # Exercise the no-data sentinel and each length of the partial word.
    bus, dev = node()
    answers = []
    for length in range(9):
        bad = can.unstuff(can.frame29(0x1000000 + length, bytes(length))[:-10])
        bad[-1] ^= 1
        bus.node.send_levels(can.stuff(bad) + [1] * 10)
        bus.node.send_levels(can.frame29(length, b"", rtr=True))
        answers.append((length, b"", True, True))
    assert t.run(bus, dev, 9 * 260 * t.BIT) == answers
    assert bus.node.acked == [False, True] * 9
    assert dev.rx.bad == 9 and dev.rx.own == 0
