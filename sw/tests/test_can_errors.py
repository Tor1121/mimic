"""CAN 2.0B §§3.1.3, 6, 7 and ISO 11898-1 fault confinement.
Inject bus levels, inspect the node's TXD separately from the resultant bus."""
import pytest

import sigrok
from mimic import peers_can as can
from mimic.asm import assemble
from mimic.drivers.can_errors import ErrorNode
from test_can import Bus, TXD, RXD, Script, run
from util import EXAMPLES

BIT = 48
PROGS = {}
for name in ("can_extended", "can_errors"):
    PROGS.update(assemble((EXAMPLES / (name + ".pio")).read_text()))


def node(peer=None):
    bus = Bus(peer or Script([]))
    n = ErrorNode(bus.sim.host, PROGS, TXD, RXD)
    bus.sim.run(BIT * 15)
    return bus, n


def drive(b, levels, tail=24):
    at = len(b.seen)
    wave = [v for v in levels for _ in range(BIT)]
    b.node.levels = [1] * at + wave
    b.sim.run(len(wave) + tail * BIT)
    return [x for x, _ in b.seen[at:]]


def fault(kind, pos):
    levels = can.frame(0x123, b"abc")
    if kind == "stuff":
        levels = ([0] if pos else []) + [pos] * 6
        start = len(levels)
    elif kind == "crc":
        levels = can.frame_bad_crc(0x123, b"abc")
        start = len(levels) - 7
    else:
        levels[pos] = 0
        start = len(levels) + pos + 1
    return levels, start


@pytest.mark.parametrize("kind,pos", [("stuff", 0), ("stuff", 1), ("crc", 0),
                                      ("form", -10), ("form", -8), ("form", -7), ("form", -2)])
def test_flag_and_recovery(kind, pos):
    b, n = node()
    levels, start = fault(kind, pos)
    ours = drive(b, levels)
    low = [i for i, v in enumerate(ours) if not v and i >= (start - 0.45) * BIT]
    assert low, (kind, n.poll(), n.errors)
    assert abs(low[0] - start * BIT) < BIT * 0.45, (low[0] / BIT, start)
    assert low == list(range(low[0], low[-1] + 1))
    assert abs(len(low) - 6 * BIT) <= 3  # EDGESYNC follows the flag edge
    assert all(ours[low[-1] + 1:low[-1] + 1 + 8 * BIT])
    if kind == "crc" or pos == -10:
        assert ours[(len(levels) - 9) * BIT + BIT // 2] == (kind == "crc")
    assert n.poll() == [] and n.errors == [kind] and (n.rec, n.tec) == (1, 0)
    b.sim.run(BIT * 12)
    ours = drive(b, can.frame(0x211, b"next"))
    assert n.poll() == [(0x211, b"next", False, False)], n.errors
    assert n.rec == 0 and ours.count(0) == BIT


def test_transmit_success():
    b, n = node(can.Node(BIT))
    n.send(0x123, b"data")
    assert run(b, n, BIT * 200) == []
    assert b.node.heard == [(0x123, b"data", False)], b.node.errors
    assert n.acked == [True] and n.own == 1 and n.tec == 0


def test_ack_error():
    b, n = node()
    n.send(0x123, b"abc")
    assert run(b, n, BIT * 200) == []
    assert n.errors == ["ack"] and n.tec == 8 and n.acked == [False]
    ours = [x for x, _ in b.seen]
    delimiter = ours.index(0) + (len(can.frame(0x123, b"abc")) - 8) * BIT
    flag = ours.index(0, delimiter - BIT)
    assert delimiter <= flag < delimiter + BIT // 2
    assert ours[flag:flag + 14 * BIT] == [0] * (6 * BIT) + [1] * (8 * BIT)


def test_passive_receiving_and_return_to_active():
    b, n = node()
    for k in range(129):
        ours = drive(b, [0] * 6, tail=12)
        assert n.poll() == []
        assert n.rec == k + 1 and n.tec == 0
        assert (0 in ours) == (k < 128), k
        b.sim.run(BIT * 12)
    assert n.state == "passive"
    drive(b, can.frame(0, b""))
    assert n.poll() == [(0, b"", False, False)]
    assert n.state == "active" and 119 <= n.rec <= 127


def test_passive_ack_exception_and_success():
    peer = can.Node(BIT, ack=False)
    b, n = node(peer)
    for k in range(17):
        n.send(0x421)
        b.sim.run(BIT * 95)
        assert n.poll() == []
        assert n.tec == min(128, 8 * (k + 1)), (k, n.errors)
    assert n.state == "passive" and n.rec == 0
    peer.ack = True
    n.send(0x421)
    b.sim.run(BIT * 95)
    n.poll()
    assert n.tec == 127 and n.state == "active"


def test_bus_off_after_transmit_form_errors_and_reintegration():
    b, n = node()
    levels = can.frame(0x321, b"")
    for k in range(32):
        # The peer drives both the ACK slot and its delimiter dominant.
        n.send(0x321)
        b.sim.run(BIT * 15)
        start = next(i for i in range(len(b.seen) - BIT * 15, len(b.seen)) if b.seen[i][0] == 0)
        ack = start + (len(levels) - 9) * BIT
        b.node.levels = [1] * ack + [0] * (2 * BIT)
        b.sim.run(BIT * 75)
        n.poll()
        assert n.errors[-1] == "form" and n.tec == (k + 1) * 8, (k, n.errors)
    assert n.state == "bus-off"
    with pytest.raises(RuntimeError):
        n.send(1)
    # Ten recessive bits followed by a dominant one never qualify.
    assert all(drive(b, ([1] * 10 + [0]) * 130, tail=0))
    b.sim.run(BIT * (127 * 11 + 5))
    n.poll()
    assert n.state == "bus-off"
    b.sim.run(BIT * 7)
    n.poll()
    assert n.state == "active" and n.rec == n.tec == 0


@pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
def test_sigrok_form_error():
    b, n = node()
    drive(b, fault("form", -7)[0])
    assert not n.poll() and n.errors == ["form"]
    fields = sigrok.decode([x & y for x, y in b.seen], 24_000_000,
                           "can:can_rx=0:nominal_bitrate=500000", "can=fields:warnings", channels=1)
    assert "ACK slot: ACK" in fields and "End of frame (EOF) must be 7 recessive bits" in fields


def test_first_bit_after_flag_dominant():
    b, n = node()
    drive(b, [0] * 13)
    assert n.poll() == [] and n.rec == 9


def test_extended_data_and_final_eof_exception():
    b, n = node()
    levels = can.frame29(0x1234567, b"\x00\xff" * 4)
    levels[-1] = 0              # last EOF bit is not a receiver form error
    ours = drive(b, levels)
    assert n.poll() == [(0x1234567, b"\x00\xff" * 4, False, True)]
    assert n.rec == 0 and ours.count(0) == BIT


def test_arbitration_loss_is_not_a_transmit_error():
    b, n = node()
    n.send(0x700)
    # Start the other sender on the same SOF.
    b.sim.run(BIT * 13)
    at = next(i for i, (ours, _) in enumerate(b.seen) if not ours)
    b.node.levels = [1] * at + [v for v in can.frame(0x400, b"a") for _ in range(BIT)]
    got = run(b, n, BIT * 160)
    assert n.lost == 1 and n.tec == 0 and n.errors == []
    assert got == [(0x400, b"a", False, False)]


def test_last_stuff_bit_is_checked_even_when_crc_itself_is_right():
    # Five equal CRC bits require one last stuff bit before the delimiter.
    b, n = node()
    stuffed = can.frame(0x28, b"abc")[:-10]
    assert stuffed[-6:-1] == [1 - stuffed[-1]] * 5
    stuffed[-1] ^= 1
    ours = drive(b, stuffed)
    assert len(stuffed) * BIT <= ours.index(0) < (len(stuffed) + 0.5) * BIT
    assert n.poll() == [] and n.errors == ["stuff"] and n.rec == 1
