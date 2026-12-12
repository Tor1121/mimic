"""Maple bus on the reference model, judged by sigrok's `maple_bus` decoder.

Run from the `sw` directory of the repository:

    export SIGROKDECODE_DIR=... LD_LIBRARY_PATH=...     # the round's decoders
    python3 -m pytest -q ../verif/heldout/runs2/maple_bus/test_maple_bus.py

What is compared with what:

- Sending (the Dreamcast's role, and the sending half of a peripheral's).
  The chip drives SDCKA and SDCKB. sigrok reads the two pads and must
  report the bytes the test sent, field by field, with a start and an end
  pattern for each packet and no warning. Three contents drawn from SEED.
- The same wire is read by this test's own reader (`own_read`), written
  from the article and not from the decoder: it also checks what sigrok
  does not look at (the shape of the start and end patterns, that one
  line changes in a phase, the least time between two edges).
- Receiving. The chip's second machine reads the lines; what it hands to
  the host is compared with what was sent.
- The other role. A second chip, in a peripheral's place, hears the first
  one's request, and answers at a peripheral's speed; sigrok reads both
  packets off the one pair of wires and the first chip reads the answer.
- Programs made wrong on purpose are not accepted.
"""
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
for p in (SW / "tests", SW, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest                              # noqa: E402

import driver as D                         # noqa: E402
import sigrok                              # noqa: E402
from mimic.sim import Sim                  # noqa: E402
from sigrok import decode                  # noqa: E402

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

SEED = 20261211
CLK_HZ = 40_000_000                        # the chip's clock; one sample a clock goes to sigrok
CLK_NS = 1e9 / CLK_HZ
SOURCE = D.PIO.read_text()
A, B = 0, 1                                # the pads: SDCKA, SDCKB (bidirectional pads, with pull-ups outside)
IDLE = 3                                   # both lines high


# ---- the bench -------------------------------------------------------------------
class Bench:
    """One chip on the two wires: maple_tx on machine 0, maple_rx on machine
    1. The wires are pulled high; `heard` is what somebody else drives on
    them, clock by clock (bit 0 SDCKA, bit 1 SDCKB, a 1 where they let go).
    A pad's input sees the wire, the chip's own level included."""

    def __init__(self, heard=(), phase_ns=150, text=None, spi=False, rx=True, rx_store=0, rx_words=512, tx_at=512):
        self.heard = list(heard)
        self.sim = Sim(pads=self.pads, spi=spi)
        progs = D.programs(text)
        self.rx = D.MapleRx(self.sim.host, progs, sm=1, pin=A, store_at=rx_store, store_words=rx_words,
                            enable=False) if rx else None
        self.tx = D.MapleTx(self.sim.host, progs, sm=0, pin=A, clk_hz=CLK_HZ, phase_ns=phase_ns,
                            store_at=tx_at, enable=False)
        self.sim.host.set_enabled(3 if rx else 1)
        self.sim.run(40)

    def pads(self):
        k = len(self.sim.out)
        other = self.heard[k] if k < len(self.heard) else IDLE
        m = self.sim.model
        return other & (m.pads_out | ~m.pads_oe) & IDLE

    def wire(self):
        return [a | b << 1 for a, b in zip(self.sim.line(A), self.sim.line(B))]

    def driven(self):
        """What this chip alone puts on the wires: a 1 where it lets go."""
        return [(o | ~e) & IDLE for o, e in zip(self.sim.out, self.sim.oe)]

    def send(self, packets, store=True, pulses=D.START_PULSES):
        for data in packets:
            self.tx._give(D.tx_words(data, pulses), store)
            self.sim.run(self.tx.clocks(len(data)))
        return not self.tx.busy()

    def received(self):
        return D.rx_packets(self.rx.words())


# ---- the judge -------------------------------------------------------------------
FIELDS = ("Size", "SrcAP", "DstAP", "Cmd", "Data", "Cksum")


def judge(wire, rate=CLK_HZ):
    """sigrok's reading of the two lines: the packets as lists of bytes (in
    the order of its fields), the patterns it names, and its warnings."""
    def ask(row):
        return decode(wire, rate, "maple_bus:sdcka=0:sdckb=1", "maple_bus=" + row, channels=2)
    packets, odd = [], []
    for line in ask("fields"):
        name, _, value = line.partition(": ")
        if name not in FIELDS or (name != "Size" and not packets):
            odd.append(line)
            continue
        if name == "Size":
            packets.append([])
        packets[-1].append((name, int(value, 16)))
    for p in packets:                                   # the fields in the article's order
        names = [n for n, _ in p]
        if names != ["Size", "SrcAP", "DstAP", "Cmd"] + ["Data"] * (len(p) - 5) + ["Cksum"]:
            odd.append(" ".join(names))
    return {"packets": [[v for _, v in p] for p in packets], "odd": odd,
            "marks": [b for b in ask("bits") if not b.startswith("Bit: ")],
            "warnings": ask("warnings")}


def accepted(found, sent):
    """sigrok saw these packets and nothing else."""
    return (found["packets"] == [list(p) for p in sent] and found["warnings"] == [] and found["odd"] == []
            and found["marks"] == ["Start pattern", "End pattern"] * len(sent))


# ---- this test's own reading of the wire ---------------------------------------
class Wrong(Exception):
    pass


def edges(wire):
    """(clock, line, new level) for every change; two lines changing in one
    clock is wrong whatever comes of it."""
    out = []
    for i in range(1, len(wire)):
        d = wire[i] ^ wire[i - 1]
        if d == 3:
            raise Wrong("both lines change at clock %d" % i)
        if d:
            out.append((i, "AB"[d >> 1], (wire[i] >> (d >> 1)) & 1))
    return out


def own_read(wire, cross_ns=125, same_ns=225, pulses=4, times=None):
    """The packets on the wire, by the article and nothing else, as lists
    of bytes. Raises Wrong for anything the article does not allow:

    - edges on different lines less than cross_ns apart, on one line less
      than same_ns apart;
    - a start that is not: A low, B low and high `pulses` times, A high;
    - a bit that is not: the clock line high (if it is not), then the data
      line to the bit's value (if it is not), then the clock line low, with
      A the clock of the first bit and the lines taking turns;
    - an end that is not: A high (if it is not), B high, B low, A low and
      high twice, B high;
    - a number of bits that is not 32 for each word and 8 more.

    `times`: a list that is given the clock of every bit's falling edge."""
    ev = edges(wire)
    when = [t for t, _, _ in ev]
    last = {}
    for (t, line, _), (t0, line0, _) in zip(ev[1:], ev):
        last[line0] = t0
        if line != line0 and (t - t0) * CLK_NS < cross_ns:
            raise Wrong("edges on A and B %d clocks apart at clock %d" % (t - t0, t))
        if line in last and (t - last[line]) * CLK_NS < same_ns:
            raise Wrong("edges on %s %d clocks apart at clock %d" % (line, t - last[line], t))
    shape = [(line, v) for _, line, v in ev]
    start = [("A", 0)] + [("B", 0), ("B", 1)] * pulses + [("A", 1)]
    end = [("B", 1), ("B", 0), ("A", 0), ("A", 1), ("A", 0), ("A", 1), ("B", 1)]
    packets, i = [], 0
    while i < len(shape):
        if shape[i:i + len(start)] != start:
            raise Wrong("not a start pattern at edge %d" % i)
        i += len(start)
        level = {"A": 1, "B": 1}
        bits, clock, data = [], "A", "B"
        while True:
            # phase 1: the clock line high
            if level[clock] == 0:
                if shape[i:i + 1] != [(clock, 1)]:
                    raise Wrong("phase 1 at edge %d" % i)
                level[clock] = 1
                i += 1
            # the end pattern begins like a bit with A as clock and B = 1
            if clock == "A" and shape[i:i + len(end)] == end and (level["B"] == 0):
                i += len(end)
                break
            # phase 2: the data line may change
            if shape[i:i + 1] == [(data, 1 - level[data])]:
                level[data] ^= 1
                i += 1
            # phase 3: the clock line low
            if shape[i:i + 1] != [(clock, 0)]:
                raise Wrong("phase 3 at edge %d, after %d bits" % (i, len(bits)))
            level[clock] = 0
            if times is not None:
                times.append(when[i])                   # the clock in which this bit is read
            i += 1
            bits.append(level[data])
            clock, data = data, clock
        if len(bits) % 32 != 8:
            raise Wrong("%d bits" % len(bits))
        packets.append([int("".join(map(str, bits[k:k + 8])), 2) for k in range(0, len(bits), 8)])
    return packets


# ---- contents ---------------------------------------------------------------------
def packet(rng, words=None):
    n = rng.randrange(0, 9) if words is None else words
    return D.packet_bytes(rng.randrange(256), rng.randrange(256), rng.randrange(256),
                          [rng.getrandbits(32) for _ in range(n)])


def content(k, packets=3):
    """Content k of the seed: three packets, the first with no payload."""
    rng = random.Random(SEED)
    for _ in range(k + 1):
        out = [packet(rng, 0)] + [packet(rng) for _ in range(packets - 1)]
    return out


def own_ok(wire, sent, **limits):
    try:
        return own_read(wire, **limits) == sent
    except Wrong:
        return False


def good(wire, sent, **limits):
    """Both readers agree that the wire carries `sent` and nothing else."""
    found = judge(wire)
    assert accepted(found, sent), {k: v for k, v in found.items() if k != "packets"}
    assert own_read(wire, **limits) == sent
    return True


# ---- sending: three contents from a seed ------------------------------------------
@pytest.mark.parametrize("k", range(3))
def test_sends(k):
    """150 ns a phase (the Dreamcast's is about 160), out of the store.
    sigrok reports the bytes sent; so does this test's reader, with the
    article's least times between edges; so does the chip's own receiver."""
    sent = content(k)
    b = Bench()
    assert b.send(sent)
    wire = b.wire()
    assert good(wire, sent)
    assert b.received() == sent
    for data in sent:                                   # and they are packets: length and checksum right
        assert D.parse(data) is not None
    # at rest the chip drives neither line
    assert b.sim.oe[-1] & IDLE == 0 and wire[-1] == IDLE


def test_what_the_decoder_printed():
    """One packet, as the report shows it."""
    data = D.packet_bytes(0x09, 0x20, 0x00, [0x00000001, 0xDEADBEEF])
    b = Bench(rx=False)
    assert b.send([data])
    lines = decode(b.wire(), CLK_HZ, "maple_bus:sdcka=0:sdckb=1", "maple_bus=fields", channels=2)
    assert lines == ["Size: 02", "SrcAP: 00", "DstAP: 20", "Cmd: 09", "Data: 01", "Data: 00", "Data: 00", "Data: 00",
                     "Data: EF", "Data: BE", "Data: AD", "Data: DE", "Cksum: 08"]
    bits = decode(b.wire(), CLK_HZ, "maple_bus:sdcka=0:sdckb=1", "maple_bus=bits", channels=2)
    assert bits[0] == "Start pattern" and bits[-1] == "End pattern" and len(bits) == 2 + 8 * len(data)
    assert "".join(x[5:] for x in bits[1:9]) == "00000010"          # most significant bit first


def test_packets_one_after_another():
    """Eight packets given to the store while the first are still on the
    wire: the driver waits for the stream, the program for the FIFO."""
    rng = random.Random(SEED + 8)
    sent = [packet(rng, rng.randrange(3)) for _ in range(8)]
    b = Bench(rx_words=400)
    for data in sent:
        b.tx.send_bytes(data)
    while b.tx.busy():
        b.sim.run(100)
    assert good(b.wire(), sent)
    assert b.received() == sent


def test_longest_packet():
    """255 payload words, 1,025 bytes: 515 words of the store, sent with
    nobody feeding the chip. 160 ns a phase (divider 3.2: a phase is six
    clocks or seven)."""
    rng = random.Random(SEED + 255)
    sent = [packet(rng, 255)]
    b = Bench(phase_ns=160, rx=False, tx_at=0)
    assert b.send(sent)
    wire = b.wire()
    assert good(wire, sent)
    listener = Bench(heard=wire, rx_words=600)          # another chip hears it: 513 words into its store
    listener.sim.run(len(wire))
    assert listener.received() == sent


def test_a_short_packet_without_the_store():
    """A packet of one payload word is eight FIFO words: written straight
    into the TX FIFO it needs no store."""
    rng = random.Random(SEED + 1)
    sent = [packet(rng, 1)]
    b = Bench()
    assert b.send(sent, store=False)
    assert good(b.wire(), sent)
    assert b.received() == sent


def test_through_the_spi_port():
    """The same driver with the chip's SPI port between host and chip."""
    sent = content(1)
    b = Bench(spi=True)
    assert b.send(sent)
    assert good(b.wire(), sent)
    assert b.received() == sent


# ---- how fast ---------------------------------------------------------------------
@pytest.mark.parametrize("phase_ns", [250, 160, 150, 125])
def test_rates_the_article_allows(phase_ns):
    """250 ns: a peripheral. 160 and 150: the Dreamcast. 125 ns: the least
    time the article gives between edges on the two lines (divider 2.5;
    every phase is two ticks, so every phase is five clocks)."""
    sent = content(2)
    b = Bench(phase_ns=phase_ns)
    assert b.send(sent)
    assert good(b.wire(), sent)
    assert b.received() == sent


@pytest.mark.parametrize("phase_ns", [100, 75, 50])
def test_faster_than_the_article(phase_ns):
    """Below 125 ns a phase the wire is right in shape and sigrok reads it,
    down to two clocks a phase (divider 1: 150 ns a bit, 6.7 Mbit/s), but
    the article's least times are not kept. The chip's receiver follows
    here too; that says less than it seems to, because in this bench the
    sender and the receiver run from one clock (see REPORT.md)."""
    sent = content(2)
    b = Bench(phase_ns=phase_ns)
    assert b.send(sent)
    assert good(b.wire(), sent, cross_ns=phase_ns, same_ns=2 * phase_ns)
    with pytest.raises(Wrong):
        own_read(b.wire())
    assert b.received() == sent


# ---- the reset sequence -----------------------------------------------------------
def test_reset_sequence():
    """A low, fourteen pulses on B, A high, no bits and no end pattern."""
    b = Bench()
    b.tx.reset()
    b.sim.run(2000)
    assert not b.tx.busy()
    wire = b.wire()
    found = judge(wire)
    assert found["marks"] == ["RESET pattern"] and found["packets"] == [] and found["warnings"] == []
    assert [(line, v) for _, line, v in edges(wire)] == [("A", 0)] + [("B", 0), ("B", 1)] * 14 + [("A", 1)]
    # the receiver takes it for a start, gets no bits, and is put back by its watchdog
    b.sim.run(1 << 14)
    sent = content(0)
    assert b.send(sent)
    assert b.received() == sent


# ---- the other role ---------------------------------------------------------------
@pytest.mark.parametrize("k", range(3))
def test_peripheral_hears_and_answers(k):
    """Two chips on one pair of wires. The first sends a request as the
    Dreamcast does. The second, in a peripheral's place, receives it and
    sends an answer at 250 ns a phase. sigrok reads both packets off the
    wires, and the first chip receives the answer."""
    rng = random.Random(SEED + 100 + k)
    request, answer = packet(rng, rng.randrange(4)), packet(rng)
    host = Bench(phase_ns=150)
    assert host.send([request])
    t0 = len(host.sim.out)
    per = Bench(heard=host.driven(), phase_ns=250)
    per.sim.run(t0 - len(per.sim.out))
    assert per.received() == [request]                  # the peripheral's host now knows what was asked
    assert per.send([answer])
    assert per.received() == [answer]                   # (it hears itself too)
    wire = per.wire()                                   # the wires: request, then answer
    assert good(wire, [request, answer])
    host.heard = per.driven()
    host.sim.run(len(wire) - t0)
    assert host.received() == [request, answer]         # its own packet, then the answer


def turnaround(spi):
    """A peripheral whose host takes the request from the RX FIFO (no
    store), and answers when the whole packet is there. Returns the wire
    and the clocks between the last edge of the request and the first of
    the answer."""
    request = D.packet_bytes(0x01, 0x20, 0x00)                      # no payload: three words in the FIFO
    answer = D.packet_bytes(0x05, 0x00, 0x20, [0x01000000, 0x000F06FE, 0, 0])
    host = Bench(rx=False)
    assert host.send([request])
    per = Bench(phase_ns=250, spi=spi, rx_store=None)
    per.heard = [IDLE] * (len(per.sim.out) + 50) + host.driven()
    words = []
    for _ in range(4000):                                           # the peripheral's host: look, and look again
        words += per.rx.words()
        if D.rx_packets(words):
            break
        per.sim.run(10)
    assert D.rx_packets(words) == [request]
    assert per.send([answer])
    wire = per.wire()
    assert good(wire, [request, answer])
    ev, n = edges(wire), len(edges(host.wire()))
    return ev[n][0] - ev[n - 1][0]


def test_peripheral_answers_through_the_spi_port():
    """How long the other side waits for an answer is the host's doing:
    it reads the request and writes the answer over SPI. The article gives
    no limit. Measured here: about 180 us through the SPI port at its
    ordinary speed (the host looks at the RX FIFO word by word, then
    writes the answer to the store). On the model's own bus, where an
    access is one clock, the answer follows at once: that shows only that
    the sender waits for the end pattern to be over."""
    direct, spi = turnaround(False), turnaround(True)
    print("turnaround: %d clocks direct, %d clocks through SPI (%.1f us)" % (direct, spi, spi * CLK_NS / 1000))
    assert 5 <= direct < 200 and 5 <= spi < 12000


def test_receiver_waits_through_a_peripherals_pauses():
    """The article: a peripheral sometimes stops for 110 to 130 us after
    the frame word and after every four words. Here the wire of a packet
    is stretched by 125 us at those places; sigrok still reads it and so
    does the receiver, whose watchdog (205 us) must not take the pause for
    the end."""
    rng = random.Random(SEED + 130)
    sent = [packet(rng, 10)]
    b = Bench(phase_ns=250, rx=False)
    assert b.send(sent)
    wire, times = b.wire(), []
    assert own_read(wire, times=times) == sent
    cuts = [times[n - 1] + 4 for n in range(32, len(times), 128)]
    assert len(cuts) == 3
    slow = []
    for i, v in enumerate(wire):
        slow += [v] * (5001 if i in cuts else 1)
    assert good(slow, sent)
    listener = Bench(heard=slow)
    listener.sim.run(len(slow))
    assert listener.received() == sent


@pytest.mark.parametrize("stretch,follows", [(1.31, True), (1.07, True), (0.93, True), (0.83, True),
                                             (0.71, True), (0.47, False)])
def test_receiver_and_a_sender_on_another_clock(stretch, follows):
    """In every test above the sender's edges fall on the receiver's own
    clock. Here the wire of a 150 ns sender is stretched or squeezed by a
    factor that is not a whole number, at three offsets, so that the edges
    fall anywhere: a phase of 196 ns down to 106 ns (4.3 clocks) is
    followed, 70 ns is not; at four clocks a phase it depends on where the
    edges fall. Everything the article allows is 125 ns or more."""
    rng = random.Random(SEED + 77)
    sent = [packet(rng) for _ in range(3)]
    b = Bench(rx=False)
    assert b.send(sent)
    wire = b.wire()
    for offset in (0.0, 0.3, 0.7):
        heard = [wire[min(int(i / stretch + offset), len(wire) - 1)] for i in range(int(len(wire) * stretch))]
        listener = Bench(heard=heard)
        listener.sim.run(len(heard) + 50)
        assert (listener.received() == sent) == follows


# ---- made wrong on purpose -----------------------------------------------------------
def changed(old, new):
    assert SOURCE.count(old) == 1, old
    return SOURCE.replace(old, new)


WRONG = {
    "the end pattern with one pulse on A":
        lambda: changed("set x, 1            side 0b01 [3]", "set x, 0            side 0b01 [3]"),
    "a 0 clocked by A goes out as a 1":
        lambda: changed("nop                 side 0b01 [1]   ; phase 2: B = 0\n    nop                 side 0b00 [1]",
                        "nop                 side 0b11 [1]\n    nop                 side 0b10 [1]"),
    "the lines do not take turns: B's bit is clocked by A again":
        lambda: changed("jmp bbit            side 0b10 [1]", "jmp pair            side 0b10 [1]"),
    "SDCKA and SDCKB exchanged":
        lambda: SOURCE.replace("side 0b01", "side 0bXX").replace("side 0b10", "side 0b01").replace("side 0bXX", "side 0b10"),
}


@pytest.mark.parametrize("what", sorted(WRONG))
def test_wrong_program_is_not_accepted(what):
    sent = content(0)
    b = Bench(text=WRONG[what](), rx=False)
    b.send(sent)
    wire = b.wire()
    assert wire.count(IDLE) < len(wire)                 # it did send something
    assert not accepted(judge(wire), sent)
    assert not own_ok(wire, sent)


@pytest.mark.parametrize("pulses", [3, 5])
def test_wrong_start_is_not_accepted(pulses):
    """The right program told to make a start pattern of three pulses, or five."""
    sent = content(0)
    b = Bench(rx=False)
    b.send(sent, pulses=pulses)
    found = judge(b.wire())
    assert not accepted(found, sent) and found["packets"] == []
    with pytest.raises(Wrong):
        own_read(b.wire())


def test_wrong_checksum_is_seen():
    """sigrok checks the checksum: a packet sent with a wrong one gets a
    warning. So does the driver's own `parse`."""
    sent = [p[:-1] + [p[-1] ^ 0x10] for p in content(0)]
    b = Bench()
    assert b.send(sent)
    found = judge(b.wire())
    assert found["packets"] == sent and found["warnings"] == ["Cksum error"] * 3
    assert not accepted(found, sent)
    got = b.received()
    assert got == sent and all(D.parse(p) is None for p in got)


LENIENT = {
    "the end pattern without B's pulse":
        lambda: changed("nop                 side 0b11 [3]   ; B high, two", "nop                 side 0b01 [3]   ; B high, two"),
    "A falls a phase late after a 1":
        lambda: changed("jmp bbit            side 0b10 [1]", "jmp bbit            side 0b11 [1]"),
    "B's pulse in the end pattern one phase long":
        lambda: changed("nop                 side 0b11 [3]   ; B high, two", "nop                 side 0b11 [1]   ; B high, two"),
}


@pytest.mark.parametrize("what", sorted(LENIENT))
def test_what_the_judge_does_not_see(what):
    """Three programs that break the article and that sigrok accepts all
    the same: it reads the bits and counts the pulses, and does not look
    at the rest of the end pattern or at the times. This test's own reader
    is what stands between such a program and a pass. (The third of them
    was this run's first program.)"""
    sent = content(0)
    b = Bench(text=LENIENT[what](), rx=False)
    b.send(sent)
    wire = b.wire()
    assert accepted(judge(wire), sent)
    with pytest.raises(Wrong):
        own_read(wire)
