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


def test_last_stuff_error_between_good_frames():
    # A bad stuff bit is still an error when all the CRC bits were right.
    # End checking must neither ACK it nor count our flag as a new error.
    b, n = node()
    drive(b, can.frame(0, b""))
    assert n.poll() == [(0, b"", False, False)]
    levels = can.frame(0x28, b"abc")
    assert levels[-16:-11] == [1 - levels[-11]] * 5
    levels[-11] ^= 1
    ours = drive(b, levels)
    start = (len(levels) - 10) * BIT
    assert_flag(ours, start)
    assert n.poll() == [] and n.errors == ["stuff"] and n.rec == 1
    b.sim.run(12 * BIT)
    drive(b, can.frame(0x123, b""))
    assert n.poll() == [(0x123, b"", False, False)]
    assert n.errors == ["stuff"] and n.rec == 0


def assert_flag(ours, start, propagation=18):
    # CAN 2.0B 3.1.3 and 6.2. At a peer sampling at 75% with the given
    # round-trip propagation, six dominant bits then eight recessive.
    # The flag must not overwrite the bit that caused the error.
    assert all(ours[:start])
    sample = start + 3 * BIT // 4 - propagation
    assert ours[sample:sample + 14 * BIT:BIT] == [0] * 6 + [1] * 8
    assert abs(ours.count(0) - 6 * BIT) <= 1


@pytest.mark.parametrize("kind,pos", [("stuff", 1), ("form", -10)])
def test_flag_starts_in_the_next_bit(kind, pos):
    b, n = node()
    b.sim.run(3 if kind == "stuff" else 0)
    levels, start = fault(kind, pos)
    assert_flag(drive(b, levels), start * BIT)
    assert n.poll() == [] and n.errors == [kind]


def test_corrupt_crc_with_recessive_delimiters():
    # Invert a bit inside the CRC sequence and stuff the result afresh.
    # No ACK, then the CRC error flag starts after the ACK delimiter.
    b, n = node()
    body = can.fields(0x123, b"")
    crc = can.msb_first(can.crc15(body) ^ 8, 15)
    levels = can.stuff(body + crc) + [1] * 10
    # Eight propagation quanta on a 16-quanta bus, three clocks each.
    assert_flag(drive(b, levels), (len(levels) - 7) * BIT, propagation=24)
    assert n.poll() == [] and n.errors == ["crc"] and n.rec == 1


def test_dominant_bit_after_form_error_flag():
    # Fault confinement rule 2 applies to form errors too.
    b, n = node()
    levels, start = fault("form", -7)
    drive(b, levels[:start] + [0] * 7)
    assert n.poll() == [] and n.errors == ["form"] and n.rec == 9


def test_send_queued_during_reception():
    # No transmission during someone else's frame except our one-bit ACK.
    # ACK delimiter, seven EOF bits and three intermission bits precede SOF.
    b, n = node()
    incoming = can.frame(0x123, b"")
    at = len(b.seen)
    b.node.levels = [1] * at + [v for v in incoming for _ in range(BIT)]
    b.sim.run(8 * BIT)
    n.send(0x555, b"\x55")
    b.sim.run((len(incoming) + 6) * BIT)
    ours = [x for x, _ in b.seen[at:]]
    ack = ours.index(0)
    slot = (len(incoming) - 9) * BIT
    assert slot <= ack < slot + BIT // 2
    assert ours[ack:ack + BIT] == [0] * BIT
    sof = ours.index(0, ack + BIT)
    assert sof >= ack + 12 * BIT
    assert n.poll() == [(0x123, b"", False, False)]
    # The identifier starts with a one. SOF must occupy exactly one bit.
    assert ours[sof:sof + 2 * BIT] == [0] * BIT + [1] * BIT


def test_late_eof_error_does_not_start_a_flag_early():
    b, n = node()
    levels, start = fault("form", -2)
    ours = drive(b, levels)
    # Skip our ACK. Even at the sixth EOF bit, signal in the next bit.
    assert_flag(ours[(start - 1) * BIT:], BIT)
    assert n.poll() == [] and n.errors == ["form"]


@pytest.mark.parametrize("kind,pos", [("stuff", 0), ("form", -2)])
def test_flag_echo_is_not_another_dominant_bit(kind, pos):
    # 500 ns of transceiver loop delay. The bus is recessive after
    # our flag. Seeing our own last bit must not cost an extra eight.
    b = Bus(Script([]), delay=12)
    n = ErrorNode(b.sim.host, PROGS, TXD, RXD)
    b.sim.run(15 * BIT)
    drive(b, fault(kind, pos)[0])
    assert n.poll() == [] and n.errors == [kind] and n.rec == 1


def test_passive_ack_exception_requires_six_recessive_bits():
    b, n = node()
    for _ in range(16):
        n.send(0x421)
        b.sim.run(90 * BIT)
        assert n.poll() == []
    assert n.state == "passive" and n.tec == 128
    # Poll as soon as the six recessive bits have passed. The result
    # must already account for the whole flag when the driver reports it.
    at = len(b.seen)
    n.send(0x421)
    b.sim.run(14 * BIT)
    sof = next(j for j in range(at, len(b.seen)) if not b.seen[j][0])
    end = sof + (len(can.frame(0x421, b"")) - 8 + 6) * BIT
    b.sim.run(end - len(b.seen))
    for _ in range(12):
        assert n.poll() == []
        if not n.busy:
            break
    assert not n.busy and n.tec == 128
    b.sim.run(20 * BIT)
    for i in range(6):
        # Leave ACK recessive. A dominant bit anywhere during the
        # passive flag defeats the missing-ACK exception (rule 3).
        at = len(b.seen)
        n.send(0x421)
        b.sim.run(14 * BIT)
        sof = next(j for j in range(at, len(b.seen)) if not b.seen[j][0])
        flag = sof + (len(can.frame(0x421, b"")) - 8) * BIT
        b.node.levels = [1] * (flag + i * BIT) + [0] * BIT
        b.sim.run(70 * BIT)
        assert all(ours for ours, _ in b.seen[flag:])
        assert n.poll() == [] and n.errors[-1] == "ack"
        assert n.tec == 128 + 8 * (i + 1)


@pytest.mark.parametrize("offset", [537, 566])
def test_competing_start_near_the_end_of_idle(offset):
    # Put the winning frame on the wire on either side of our nominal
    # start. The winner must be received intact and see a dominant ACK.
    b, n = node()
    n.send(0x700)
    at = len(b.seen) + offset
    levels = can.frame(0x400, b"a")
    b.node.levels = [1] * at + [v for v in levels for _ in range(BIT)]
    b.sim.run(160 * BIT)
    assert n.poll() == [(0x400, b"a", False, False)]
    assert n.errors == [] and n.tec == 0
    assert b.seen[at + (len(levels) - 9) * BIT + 3 * BIT // 4][0] == 0


def test_next_frame_waits_for_the_whole_message():
    # A CAN sender cannot pause halfway through a frame. After one
    # success let the host stall between the first two words of the next.
    b, n = node(can.Node(BIT))
    n.send(0x123)
    assert run(b, n, 120 * BIT) == [] and n.acked == [True]
    put = n.host.put

    def slow_put(sm, word):
        put(sm, word)
        n.host.put = put
        start = len(b.seen)
        b.sim.run(20 * BIT)
        assert all(ours for ours, _ in b.seen[start:])

    n.host.put = slow_put
    n.send(0x555, b"abcdefgh")
    assert run(b, n, 200 * BIT) == []
    assert b.node.heard == [(0x123, b"", False), (0x555, b"abcdefgh", False)]
    assert n.acked == [True, True]


def test_reintegration_on_separate_runs_of_eleven():
    # Start one transmit error from bus-off, with a passive flag.
    # Only the software counters are seeded. All chip changes go over
    # the normal host interface.
    b, n = node()
    n.tec = 248
    n._direction()
    n.send(0x321)
    b.sim.run(15 * BIT)
    sof = next(i for i, (ours, _) in enumerate(b.seen) if not ours)
    ack = sof + (len(can.frame(0x321, b"")) - 9) * BIT
    b.node.levels = [1] * ack + [0] * (2 * BIT)
    b.sim.run(75 * BIT)
    assert n.poll() == [] and n.state == "bus-off"
    # Each dominant bit interrupts the count of recessive bits, but
    # must preserve every completed group. Stop one bit short.
    levels = [0] * 3 + ([1] * 11 + [0]) * 127 + [1] * 10
    assert all(drive(b, levels, tail=0))
    assert n.poll() == [] and n.state == "bus-off"
    b.sim.run(2 * BIT)
    assert n.poll() == [] and n.state == "active"


@pytest.mark.parametrize("offset", range(562 - BIT, 562 + 1))
def test_competing_start_throughout_last_idle_bit(offset):
    # The queued frame would start at clock 562. Sweep one full bit
    # before it through simultaneous SOF, including the failure at 518.
    b, n = node()
    n.send(0x700)
    at = len(b.seen) + offset
    levels = can.frame(0x400, b"a")
    b.node.levels = [1] * at + [v for v in levels for _ in range(BIT)]
    b.sim.run(offset + len(levels) * BIT)
    # At 75% the winner must see its own bits except for our ACK.
    samples = [a & p for a, p in b.seen[at + 3 * BIT // 4::BIT]]
    assert samples == levels[:-9] + [0] + levels[-8:]
    # The first identifier bit is recessive. Even allowing half a
    # bit of round-trip propagation, our SOF must have ended by its
    # sample point. Measure relative to the peer's actual falling edge.
    assert b.seen[at + BIT + BIT // 4][0] == 1
    assert n.poll() == [(0x400, b"a", False, False)]
    assert n.errors == [] and n.tec == n.rec == 0
    if offset == 518:
        # We deferred before SOF. The whole queued frame must still
        # be available to send after the winner's EOF and intermission.
        assert all(ours for ours, _ in b.seen[at:at + BIT])
        assert n.busy and n.lost == 0
        b.node = can.Node(BIT)
        assert run(b, n, 90 * BIT) == []
        assert b.node.heard == [(0x700, b"", False)]
        assert n.acked == [True] and n.errors == []


def test_delayed_echo_of_our_dominant_bit_is_not_arbitration_loss():
    # With a 500 ns loop delay, RXD can still show the previous bit
    # when TXD is read back. Our alternating identifier must go out
    # intact. Only a recessive TXD can lose arbitration.
    b = Bus(can.Node(BIT), delay=12)
    n = ErrorNode(b.sim.host, PROGS, TXD, RXD)
    b.sim.run(15 * BIT)
    n.send(0x555, b"a")
    assert run(b, n, 100 * BIT) == []
    assert b.node.heard == [(0x555, b"a", False)]
    assert n.lost == 0 and n.errors == [] and n.acked == [True]
