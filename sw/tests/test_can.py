"""A CAN node on three state machines (sw/examples/can.pio: transmitter,
arbiter, receiver), with the line coder stuffing on levels and the CRC unit
checking CRC-15, against a bus model written from the specification
(mimic/peers_can.py)."""
import random

import pytest

from mimic import peers_can as can
from mimic.asm import assemble
from mimic.drivers.can import CanNode, CanRx, CanTx
from mimic.paths import span
from mimic.sim import Sim

from util import EXAMPLES

TXD, RXD = 4, 5
BIT = 24                            # chip clocks a bit: 1 Mbit/s from 24 MHz
RX_BIT = BIT
PROGS = assemble((EXAMPLES / "can.pio").read_text())
OTHER_PADS = 0xFFFFFF & ~(1 << TXD | 1 << RXD)     # every pad the node does not use is high: it must not matter


class Bus:
    """The chip's TXD and RXD and one other node on a bus: the bus is
    dominant when either drives it so. A transceiver pulls its TXD up, and
    takes `delay` clocks to show the bus on RXD."""

    def __init__(self, node, delay=0):
        self.node, self.level, self.seen = node, 1, []
        self.rxd = [1] * (delay + 1)
        self.sim = Sim(pads=self.pads)

    def pads(self):
        m = self.sim.model if hasattr(self, "sim") else None
        ours = 1
        if m is not None and (m.pads_oe >> TXD) & 1:
            ours = (m.pads_out >> TXD) & 1
        theirs = self.node.clock(self.level)
        self.level = ours & theirs
        self.seen.append((ours, theirs))
        self.rxd.append(self.level)
        return (self.rxd.pop(0) << RXD) | (ours << TXD) | OTHER_PADS


def frames(seed, n):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        data = bytes(rng.choice([0, 255, rng.randrange(256)]) for _ in range(rng.randrange(9)))
        out.append((rng.choice([0, 0x7FF, rng.randrange(0x800)]), data))
    return out


# ---- the transmitter (with its arbiter) ----------------------------------------

def transmitter(node=None, bit=BIT, delay=0):
    bus = Bus(node or can.Node(bit), delay)
    tx = CanTx(bus.sim.host, 0, 2, PROGS, TXD, RXD, clk_hz=24e6, bitrate=24e6 / bit)
    return bus, tx


def send_all(bus, tx, clocks):
    for _ in range(clocks // 100):
        bus.sim.run(100)
        tx.poll()


@pytest.mark.parametrize("seed", range(4))
def test_frames_sent_are_heard_and_acknowledged(seed):
    """The host writes identifier, data and CRC; the stuff bits are the
    chip's. Another node hears every frame, finds nothing wrong with it,
    and its acknowledgement is seen."""
    bus, tx = transmitter()
    sent = [(0, b""), (0x7FF, bytes([0xFF] * 8)), (0x555, bytes(8)), (0x0F0, b"\x00\x00\x00\x1f")] + frames(seed, 6)
    for ident, data in sent:
        tx.send(ident, data)
    send_all(bus, tx, BIT * 150 * len(sent))
    assert bus.node.errors == []
    assert bus.node.heard == [(i, d, False) for i, d in sent]
    assert tx.acked == [True] * len(sent) and tx.lost == 0 and tx.idle()


def test_every_length_goes_out_and_a_remote_request():
    """Among them the lengths for which count and frame fill whole words."""
    bus, tx = transmitter()
    sent = [(0x100 + n, bytes(range(0x30, 0x30 + n))) for n in range(9)]
    for ident, data in sent:
        tx.send(ident, data)
    tx.send(0x321, b"", rtr=True)
    send_all(bus, tx, BIT * 150 * 10)
    assert bus.node.heard == [(i, d, False) for i, d in sent] + [(0x321, b"", True)]
    assert tx.acked == [True] * 10


@pytest.mark.parametrize("off", [-0.01, 0.01])
def test_the_listener_s_clock_is_off(off):
    """Our bits are as long as our clock makes them; a listener follows
    their edges. The longest frames there are."""
    bus, tx = transmitter(can.Node(BIT * (1 + off)))
    sent = [(0, bytes(8)), (0x7FF, bytes([0xFF] * 8)), (0x2AA, bytes([0x55] * 8)), (0x0F0, bytes([0x0F] * 8))]
    for ident, data in sent:
        tx.send(ident, data)
    send_all(bus, tx, BIT * 160 * len(sent))
    assert bus.node.errors == []
    assert bus.node.heard == [(i, d, False) for i, d in sent]
    assert tx.acked == [True] * len(sent)


def test_a_frame_nobody_acknowledges():
    bus, tx = transmitter(can.Node(BIT, ack=False))
    tx.send(0x123, b"\x01\x02")
    send_all(bus, tx, BIT * 150)
    assert bus.node.heard == [(0x123, b"\x01\x02", False)]
    assert tx.acked == [False]


def test_it_waits_for_a_frame_on_the_bus_to_end():
    """Queued at every moment of another node's frame: ours never cuts in."""
    for late in range(0, BIT * 70, BIT * 9 + 7):
        bus, tx = transmitter()
        bus.node.send(0x2AA, bytes([0x55, 0, 0, 0xFF, 0x12]))
        bus.sim.run(BIT * 12 + late)
        tx.send(0x111, b"us")
        send_all(bus, tx, BIT * 300)
        assert bus.node.errors == [] and bus.node.heard == [(0x111, b"us", False)], late
        assert tx.acked == [True] and tx.lost == 0, late


# ---- the receiver ------------------------------------------------------------

RX_BIT = 24                         # 1 Mbit/s from 24 MHz: three clocks a tick, eight ticks a bit


def receiver(node=None, bit=RX_BIT, delay=0, node_bit=None):
    """The chip at `bit` clocks a bit (24: 1 Mbit/s from 24 MHz) and another node."""
    bus = Bus(node or can.Node(node_bit or bit), delay)
    rx = CanRx(bus.sim.host, 1, PROGS["can_rx"], TXD, RXD, clk_hz=24e6, bitrate=24e6 / bit)
    bus.sim.run(bit * 10)                           # eight quiet bit times, and it knows the bus is idle
    return bus, rx


def hear(bus, rx, clocks):
    """Run, with the host reading the FIFO every hundred clocks."""
    got = []
    for _ in range(clocks // 100):
        bus.sim.run(100)
        got += rx.frames()
    return got


@pytest.mark.parametrize("seed", range(4))
def test_frames_are_received_and_acknowledged(seed):
    bus, rx = receiver()
    sent = [(0, b""), (0x7FF, bytes([0xFF] * 8)), (0x555, bytes(8)), (0x0F0, b"\x00\x00\x00\x1f")] + frames(seed, 8)
    for ident, data in sent:
        bus.node.send(ident, data)
    got = hear(bus, rx, RX_BIT * 160 * len(sent))
    assert got == [(i, d, False) for i, d in sent]
    assert bus.node.acked == [True] * len(sent)
    assert rx.bad == 0


def test_every_length_and_a_remote_request():
    bus, rx = receiver()
    sent = [(0x100 + n, bytes(range(0xA0, 0xA0 + n))) for n in range(9)]
    for ident, data in sent:
        bus.node.send(ident, data)
    bus.node.send(0x321, b"", rtr=True)
    got = hear(bus, rx, RX_BIT * 160 * 10)
    assert got == [(i, d, False) for i, d in sent] + [(0x321, b"", True)]
    assert bus.node.acked == [True] * 10


def stuffed_at(where):
    """Frames with a stuff bit right after the given bit of the frame
    (counted before stuffing; 18 is the last bit of the length)."""
    rng = random.Random(where)
    out = []
    while len(out) < 3:
        ident, data = rng.randrange(0x800), bytes(rng.choice([0, 255, rng.randrange(256)]) for _ in range(rng.randrange(9)))
        body = can.fields(ident, data)
        body += can.msb_first(can.crc15(body), 15)
        at = {-1: len(body) - 1, -2: len(body) - 16}.get(where, where)
        if len(can.stuff(body[:at + 1])) - (at + 1) > len(can.stuff(body[:at])) - at:
            out.append((ident, data))
    return out


@pytest.mark.parametrize("where", [18, -2, -1, 11, 14])
def test_a_stuff_bit_wherever_the_program_changes_loops(where):
    """After the last bit of the length, of the data, of the CRC: the places
    where the program leaves one loop for another."""
    bus, rx = receiver()
    sent = stuffed_at(where)
    for ident, data in sent:
        bus.node.send(ident, data)
    got = hear(bus, rx, RX_BIT * 160 * len(sent))
    assert got == [(i, d, False) for i, d in sent]
    assert bus.node.acked == [True] * len(sent)


def test_a_bad_frame_is_not_acknowledged_and_the_next_is_received():
    bus, rx = receiver()
    bus.node.send(0x111, b"abc")
    bus.node.send_levels(can.frame_bad_crc(0x222, b"defgh"))
    bus.node.send(0x333, b"ijklmnop")
    got = hear(bus, rx, RX_BIT * 160 * 3)
    assert got == [(0x111, b"abc", False), (0x333, b"ijklmnop", False)]
    assert bus.node.acked == [True, False, True]
    assert rx.bad == 1


def test_a_frame_with_a_29_bit_identifier_is_a_bad_frame():
    """The program does not know them. It takes other bits for the length,
    so it may still be counting when the frame is over: the frame after such
    a one is only safe after a pause."""
    bus, rx = receiver()
    bus.node.send_levels(can.frame29(0x1234567, b"qr"))
    got = hear(bus, rx, RX_BIT * 300)
    bus.node.send(0x444, b"s")
    got += hear(bus, rx, RX_BIT * 160)
    assert got == [(0x444, b"s", False)]
    assert bus.node.acked == [False, True]
    assert rx.bad == 1


@pytest.mark.parametrize("late", range(0, RX_BIT * 60, RX_BIT * 7 + 5))
def test_started_in_the_middle_of_a_frame(late):
    """The machine is switched on while a frame is on the bus: it must not
    take part of it for a frame, and must have found its feet by the next."""
    bus = Bus(can.Node(RX_BIT))
    bus.node.send(0x2AA, bytes([0x55, 0, 0, 0xFF, 0x12]))
    bus.node.send(0x2AB, b"next")
    bus.sim.run(RX_BIT * 12 + late)
    rx = CanRx(bus.sim.host, 1, PROGS["can_rx"], TXD, RXD, clk_hz=24e6, bitrate=1e6)
    got = hear(bus, rx, RX_BIT * 300)
    assert got == [(0x2AB, b"next", False)]
    assert bus.node.acked[-1] is True


@pytest.mark.parametrize("bit,off", [(96, -0.01), (96, 0.01), (48, -0.006), (48, 0.006), (24, -0.003), (24, 0.003)])
def test_the_other_node_s_clock_is_off(bit, off):
    """The ticks follow the edges of the bus, so what counts is how far the
    two clocks drift apart between two edges, which is five bit times at
    most: half a tick, a sixteenth of a bit, less the one clock by which an
    edge can be seen late. 250 kbit/s, 500 kbit/s and 1 Mbit/s from 24 MHz."""
    bus, rx = receiver(bit=bit, node_bit=bit * (1 + off))
    sent = frames(bit, 8) + [(0x7FF, bytes([0xFF] * 8)), (0, bytes(8)), (0x2AA, bytes([0, 0xFF] * 4))]
    for ident, data in sent:
        bus.node.send(ident, data)
    got = hear(bus, rx, bit * 165 * len(sent))
    assert got == [(i, d, False) for i, d in sent]
    assert bus.node.acked == [True] * len(sent)


@pytest.mark.parametrize("delay,sample", [(1, 0.6), (3, 0.75), (6, 0.75), (9, 0.875), (0, 0.875)])
def test_a_transceiver_that_takes_its_time(delay, sample):
    """RXD shows the bus, our own ACK included, some clocks late (6 clocks
    are a quarter of a bit here), so the ACK is late by as much. The other
    node looks at the ACK slot where it looks at every bit."""
    bus, rx = receiver(node=can.Node(RX_BIT, sample=sample), delay=delay)
    sent = frames(delay, 6)
    for ident, data in sent:
        bus.node.send(ident, data)
    got = hear(bus, rx, RX_BIT * 160 * len(sent))
    assert got == [(i, d, False) for i, d in sent]
    assert bus.node.acked == [True] * len(sent)


def test_a_bus_stuck_low_is_not_a_frame():
    class Stuck:
        def clock(self, level):
            return 0
    bus, rx = receiver(node=Stuck())
    assert hear(bus, rx, RX_BIT * 600) == []


def test_the_ack_is_one_bit_time_in_the_slot():
    bus, rx = receiver()
    bus.node.send(0x123, b"\x01\x02")
    hear(bus, rx, RX_BIT * 160)
    f = can.frame(0x123, b"\x01\x02")
    low = [i for i, (ours, _) in enumerate(bus.seen) if ours == 0]
    start = next(i for i, (_, theirs) in enumerate(bus.seen) if theirs == 0)
    slot = start + (len(f) - 9) * RX_BIT
    assert low and low == list(range(low[0], low[-1] + 1))
    assert slot - 2 <= low[0] <= slot + RX_BIT // 4
    assert slot + RX_BIT * 3 // 4 <= low[-1] <= slot + RX_BIT + RX_BIT // 4


# ---- transmitter, arbiter and receiver together: a node ------------------------

def node(other=None, bit=BIT, delay=0):
    bus = Bus(other or can.Node(bit), delay)
    n = CanNode(bus.sim.host, PROGS, TXD, RXD, clk_hz=24e6, bitrate=24e6 / bit)
    bus.sim.run(bit * 10)
    return bus, n


def run(bus, n, clocks):
    got = []
    for _ in range(clocks // 100):
        bus.sim.run(100)
        got += n.poll()
    return got


def test_a_node_reads_its_own_frame_back_and_does_not_acknowledge_it():
    bus, n = node(can.Node(BIT, ack=False))
    n.send(0x123, b"\x01\x02")
    got = run(bus, n, BIT * 200)
    assert bus.node.heard == [(0x123, b"\x01\x02", False)]
    assert got == [] and n.rx.bad == 0 and n.rx.own == 1
    assert n.tx.acked == [False]


@pytest.mark.parametrize("seed", range(3))
def test_traffic_both_ways(seed):
    """Both ends have frames to send all the time. Every frame arrives
    once, at the other end, and is acknowledged."""
    bus, n = node()
    rng = random.Random(seed)
    ours, theirs = frames(seed, 6), frames(seed + 100, 6)
    got = []
    for k in range(6):
        bus.node.send(*theirs[k])
        bus.sim.run(rng.randrange(BIT * 140))         # ours is queued at any moment of theirs
        n.send(*ours[k])
        got += run(bus, n, BIT * 400)
    assert bus.node.errors == []
    assert got == [(i, d, False) for i, d in theirs]
    assert bus.node.heard == [(i, d, False) for i, d in ours]
    assert n.tx.acked == [True] * 6 and bus.node.acked == [True] * 6
    assert n.rx.own == 6 and n.rx.bad == 0


@pytest.mark.parametrize("ours,theirs", [(0x555, 0x554), (0x400, 0x3FF), (0x7FF, 0x000), (0x123, 0x122)])
def test_both_start_at_once_and_the_lower_identifier_goes_first(ours, theirs):
    """Both nodes have a frame ready when the bus falls quiet, so they
    start together. Ours has the higher identifier: we leave the bus at the
    first bit that differs, their frame comes through whole and is received
    and acknowledged by us, and ours follows it."""
    bus, n = node()
    bus.node.send(0x100, b"first")                    # something to wait for, so that both are ready together
    bus.sim.run(BIT * 20)
    bus.node.send(theirs, b"theirs")
    n.send(ours, b"ours")
    got = run(bus, n, BIT * 500)
    assert bus.node.errors == []
    assert got == [(0x100, b"first", False), (theirs, b"theirs", False)]
    assert bus.node.heard == [(ours, b"ours", False)]
    assert bus.node.acked == [True, True] and n.tx.acked == [True]
    assert n.tx.lost == 1 and n.rx.own == 1 and n.rx.bad == 0


@pytest.mark.parametrize("ours,theirs", [(0x554, 0x555), (0x000, 0x7FF), (0x122, 0x123)])
def test_both_start_at_once_and_ours_is_the_lower(ours, theirs):
    bus, n = node()
    bus.node.send(0x100, b"first")
    bus.sim.run(BIT * 20)
    bus.node.send(theirs, b"theirs")
    n.send(ours, b"ours")
    got = run(bus, n, BIT * 500)
    assert bus.node.errors == []
    assert got == [(0x100, b"first", False), (theirs, b"theirs", False)]
    assert bus.node.heard == [(ours, b"ours", False)]
    assert n.tx.lost == 0 and n.tx.acked == [True] and bus.node.acked == [True, True]


# ---- when a waiting transmitter may start --------------------------------------
#
# A frame may begin when the bus has been recessive for eleven bit times: the
# bit after the ACK slot, seven that end the frame, three of intermission.
# The one dominant bit in the middle of that quiet is the ACK. A transmitter
# that looked at the bus once a bit time could step over it: an ACK seen
# through a slow transceiver is a clock shorter than a bit time here, and one
# sent by another node is as long as that node's clock makes it. It then
# counted the quiet before the ACK as well, and started inside the end of the
# frame it had just lost to. Found on December 9 by trying a transceiver's
# delay together with a lost arbitration, which no test had done. The
# transmitter now looks twice a bit time.

class Script:
    """A bus level for each clock, as another node would drive it."""

    def __init__(self, levels):
        self.levels, self.t = levels, 0

    def clock(self, level):
        self.t += 1
        return self.levels[self.t - 1] if self.t <= len(self.levels) else 1


def first_start(bus, after):
    return next((i for i, (ours, _) in enumerate(bus.seen) if i > after and ours == 0), None)


@pytest.mark.parametrize("width", [BIT - 1, BIT, BIT * 5 // 8 + 2])
def test_one_dominant_bit_is_never_stepped_over(width):
    """A frame is waiting. The bus is quiet for a long time but for one
    dominant bit, a clock short of a bit time, a whole one, or as short as
    the program is written to catch. At whatever moment that bit comes, the
    frame does not start before the bus has been quiet for ten and a half
    bit times after it, and starts within eleven and a half. (Ten would do
    for CAN, which takes a start in the last bit of the intermission for a
    start; ten and a half is what the program is written for, 22 looks, and
    one look fewer is a fault this test is to notice.)"""
    for phase in range(2 * BIT):
        quiet = 9 * BIT + phase                   # less than eleven bit times: no start before the pulse
        bus, tx = transmitter(Script([1] * quiet + [0] * width))
        tx.send(0x123, b"\x01")
        tx.poll()
        assert first_start(bus, 0) is None
        bus.sim.run(quiet + width - len(bus.seen) + 14 * BIT)
        end = quiet + width
        start = first_start(bus, 0)
        assert start is not None, "phase %d: it never started" % phase
        assert 10.5 * BIT <= start - end <= 11.5 * BIT, "phase %d: started %.2f bit times after the dominant bit" % (
            phase, (start - end) / BIT)


@pytest.mark.parametrize("delay", [0, 3, 5, 6, 8])
def test_a_frame_that_lost_the_bus_does_not_start_again_inside_the_winner_s(delay):
    """Both start together and ours loses at the first bit that differs.
    The driver starts the transmitter afresh while the winner's frame is
    still on the bus, and at the end of that frame our own receiver sends
    the ACK, which the waiting transmitter sees through the transceiver's
    delay. Every frame arrives, at every phase of the two clocks."""
    for pre in range(0, BIT, 2):
        bus = Bus(can.Node(BIT), delay)
        n = CanNode(bus.sim.host, PROGS, TXD, RXD, clk_hz=24e6, bitrate=24e6 / BIT)
        bus.sim.run(BIT * 10 + pre)
        bus.node.send(0x100, b"first")
        bus.sim.run(BIT * 20)
        bus.node.send(0x3FF, b"theirs")
        n.send(0x400, b"ours")
        got = run(bus, n, BIT * 500)
        assert bus.node.errors == [], "phase %d" % pre
        assert got == [(0x100, b"first", False), (0x3FF, b"theirs", False)]
        assert bus.node.heard == [(0x400, b"ours", False)]
        assert bus.node.acked == [True, True] and n.tx.acked == [True]


def test_a_slow_host_never_leaves_a_frame_without_bits():
    """A frame is up to four words in the FIFO. A host that takes fifty bit
    times over each (a microcontroller running a script, with other things
    to do) is far slower than the bus, and a transmitter that began with
    the first word would run out of bits in the middle of the frame. It
    waits for the flag the driver raises when all the words are in. (A
    fault planted in the program showed that no test asked this: without
    that wait every test still passed, the driver of the tests being as
    fast as it likes.)"""
    bus = Bus(can.Node(BIT))
    tx = CanTx(bus.sim.host, 0, 2, PROGS, TXD, RXD, clk_hz=24e6, bitrate=24e6 / BIT)
    put = bus.sim.host.put

    def slow_put(sm, word):
        bus.sim.run(BIT * 50)
        put(sm, word)

    bus.sim.host.put = slow_put
    sent = [(0x123, bytes(range(8))), (0x7FF, b""), (0x001, b"\xff" * 8)]
    for ident, data in sent:
        tx.send(ident, data)
    for _ in range(40):
        bus.sim.run(BIT * 20)
        tx.poll()
    assert bus.node.errors == []
    assert bus.node.heard == [(i, d, False) for i, d in sent]
    assert tx.acked == [True] * 3


def test_every_bit_we_send_is_one_bit_time_to_the_clock():
    """The start bit and every bit after it: `TXD` changes only on a grid
    of 24 clocks from the start bit's first clock. (Another node would
    forgive a start bit a tick too long by getting in step again at the
    next edge, which is why no test of frames arriving noticed one.)"""
    bus, tx = transmitter(can.Node(BIT))
    tx.send(0x555, bytes([0x55, 0xAA, 0x0F, 0x00, 0xFF]))
    send_all(bus, tx, BIT * 200)
    assert bus.node.heard == [(0x555, bytes([0x55, 0xAA, 0x0F, 0x00, 0xFF]), False)] and tx.acked == [True]
    ours = [o for o, _ in bus.seen]
    start = ours.index(0)
    edges = [i for i in range(start, len(ours)) if ours[i] != ours[i - 1]]
    assert len(edges) > 40
    assert all((e - start) % BIT == 0 for e in edges), [(e - start) % BIT for e in edges if (e - start) % BIT]


def test_another_node_s_start_at_any_moment_near_ours():
    """Our frame is ready and the bus is quiet; another node starts its
    frame at each clock of the two bit times around the moment ours would
    start. Either the two start together and the arbiter sorts them out,
    or ours waits. Never does ours start late into the other's start bit,
    which a transmitter that did not look at the bus last thing would do."""
    for theirs_at in range(BIT * 10, BIT * 12 + 1):
        bus = Bus(can.Node(BIT))
        n = CanNode(bus.sim.host, PROGS, TXD, RXD, clk_hz=24e6, bitrate=24e6 / BIT)
        bus.sim.run(BIT * 12)
        n.send(0x400, b"ours")
        n.poll()                                       # ours starts 86 ticks from here if nothing happens
        bus.sim.run(theirs_at)
        bus.node.send(0x3FF, b"theirs")
        got = run(bus, n, BIT * 400)
        assert bus.node.errors == [], theirs_at
        assert got == [(0x3FF, b"theirs", False)] and bus.node.heard == [(0x400, b"ours", False)], theirs_at
        assert n.tx.acked == [True] and bus.node.acked == [True], theirs_at


def test_on_a_quiet_bus_the_start_bit_comes_88_ticks_after_the_flag():
    """Counted from the program by the path tool: the wait for the flag,
    the count, the counter, 21 looks four ticks apart and the last look
    make 88 ticks at the least. On the model, with a tick of 3 clocks and
    the pad changing a clock after its instruction, the start bit begins
    265 to 267 clocks after the driver has raised the flag, at whatever
    phase of the machine's ticks the driver does so. A tick more anywhere
    on the way is a fault no other node would see, and this notices."""
    tx_prog = PROGS["can_tx"]
    assert span(tx_prog, 0, tx_prog.labels["go"]).least == 88
    seen = set()
    for phase in range(12):
        bus, tx = transmitter(can.Node(BIT))
        bus.sim.run(BIT * 12 + phase)
        tx.send(0x123, b"\x01")
        tx.poll()
        flag = len(bus.seen)
        bus.sim.run(BIT * 13)
        seen.add(first_start(bus, 0) - flag)
    assert seen == {88 * 3 + 1, 88 * 3 + 2, 88 * 3 + 3}


class AckOnlyFor(Script):
    """Hears nothing and sends nothing, but pulls the bus low for a part of
    the ACK slot of a frame whose length it has been told: from `lo` to
    `hi` of the way through the slot, counted from our start bit."""

    def __init__(self, bits_before_slot, lo, hi):
        super().__init__([])
        self.n, self.lo, self.hi, self.t0, self.was = bits_before_slot, lo, hi, None, 1

    def clock(self, level):
        self.t += 1
        if self.t0 is None and self.was == 1 and level == 0:
            self.t0 = self.t                                  # our start bit's first clock on the bus
        self.was = level
        if self.t0 is None:
            return 1
        at = (self.t - self.t0) / BIT - self.n
        return 0 if self.lo <= at < self.hi else 1


@pytest.mark.parametrize("lo,hi,acked", [(10 / 24, 15 / 24, True), (0.0, 9 / 24, False), (16 / 24, 1.0, False), (0.0, 1.0, True)])
def test_where_in_the_ack_slot_the_transmitter_looks(lo, hi, acked):
    """The program reads the pins at its tick 6 of the slot's 8, three
    quarters of the way. On the wire that is sooner: an input passes two
    flip-flops and a pad changes a clock after its instruction, so at 24
    clocks a bit the bus is read as it was about 13 clocks into the slot,
    a little past the middle. No test held the program to either: a tick
    sooner or later still found an ACK that fills the slot. Here the bus is
    low for a part of the slot only, and a tick either way misses it."""
    ident, data = 0x2A5, b"\x5a\xc3"
    bits = len(can.frame(ident, data)) - 9                    # from the start bit to the end of the CRC delimiter
    bus, tx = transmitter(AckOnlyFor(bits, lo, hi))
    tx.send(ident, data)
    send_all(bus, tx, BIT * 200)
    assert tx.acked == [acked]


def test_the_transceiver_s_delay_has_the_limit_the_notes_give():
    """docs/can-notes.md works out from the programs that `RXD` may be late
    by less than three ticks of the transmitter, 9 clocks here: the arbiter
    reads the pins 12 clocks into our bit, and our own last bit is on `RXD`
    for the delay and 3 clocks more. Eight clocks work (the test above); at
    nine the arbiter takes our own dominant bit for another node's and
    gives the bus up in every frame. If this test fails because nine work,
    the moment the arbiter reads has moved and the notes are wrong."""
    bus = Bus(can.Node(BIT), 9)
    n = CanNode(bus.sim.host, PROGS, TXD, RXD, clk_hz=24e6, bitrate=24e6 / BIT)
    bus.sim.run(BIT * 12)
    n.send(0x2AA, b"\x55")                              # recessive after dominant, over and over
    run(bus, n, BIT * 300)
    assert n.tx.lost > 0 and n.tx.acked == []


def test_the_ack_begins_one_or_two_ticks_into_the_slot_at_every_phase():
    """The receiver reads each bit at its tick 6 of 8 and switches the ACK
    on two ticks later, on the bit boundary as it sees it; its ticks follow
    the bus's edges through two flip-flops, so on the wire the ACK begins 3
    or 6 clocks into the slot, whatever the phase of the other node's bits
    against the chip's clock. The older test above allows a quarter of a
    bit either way, and a receiver that read every bit a tick too soon
    passed it."""
    begins = set()
    for phase in range(RX_BIT):
        bus, rx = receiver()
        bus.sim.run(phase)
        bus.node.send(0x123, b"\x01\x02")
        hear(bus, rx, RX_BIT * 160)
        low = [i for i, (ours, _) in enumerate(bus.seen) if ours == 0]
        start = next(i for i, (_, theirs) in enumerate(bus.seen) if theirs == 0)
        slot = start + (len(can.frame(0x123, b"\x01\x02")) - 9) * RX_BIT
        assert low and low == list(range(low[0], low[-1] + 1)) and len(low) == RX_BIT, phase
        begins.add(low[0] - slot)
    assert begins == {3, 6}
