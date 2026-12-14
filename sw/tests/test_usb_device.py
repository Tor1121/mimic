"""Towards a low-speed USB device (model only so far, docs/usb-notes.md).
Here: a machine that recognises the tokens addressed to this device, a
machine that receives the data packet after one, and a machine that sends
the handshake, against a host whose clock is a little off the chip's."""
import random

import pytest

from mimic import peers_usb as usb_ls
from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers import usb_device
from mimic.drivers.usb_device import UsbDevice
from util import EXAMPLES, Bench

DP, DM = 2, 3
ADDR, ENDP = 0x5A, 0
BIT = 16                    # chip clocks per bit time, nominally

def word(bits):
    return sum(b << k for k, b in enumerate(bits))


def token_word(name, addr=ADDR, endp=ENDP):
    """A whole token, sync included, as it sits in the ISR after 32 right
    shifts: from the test host's description, not the driver's."""
    return word(usb_ls.SYNC + usb_ls.token(name, addr, endp))


class Bus:
    """The host's line and the device's pads on one pair of wires."""

    def __init__(self, line, addr=ADDR, pause=0):
        """line: a usb_ls.Line (a fixed sequence) or a usb_ls.Host (one that reacts).
        pause: clocks that pass after each register access of the driver,
        once the device is set up. 0: the driver does everything in no time,
        which no real one does."""
        self.line, self.i, self.seen = line, -1, []
        self.b = Bench(pads=self.pads)
        if pause:
            reg = self.b.bus
            write, read = reg.write, reg.read

            def slow_write(addr, data):
                write(addr, data)
                if hasattr(self, "dev"):
                    self.b.run(pause)

            def slow_read(addr):
                value = read(addr)
                if hasattr(self, "dev"):
                    self.b.run(pause)
                return value
            reg.write, reg.read = slow_write, slow_read
        progs = assemble((EXAMPLES / "usb_device.pio").read_text())
        self.dev = UsbDevice(self.b.host, progs, DP, clk_hz=24e6, addr=addr)
        self.i, self.seen = -1, []

    def pads(self):
        self.i += 1
        model = self.b.model if hasattr(self, "b") else None
        dev = [None, None]
        if model is not None:
            oe, out = model.pads_oe, model.pads_out
            for k, pad in enumerate((DP, DM)):
                if (oe >> pad) & 1:
                    dev[k] = (out >> pad) & 1
        driven = int(dev[0] is not None or dev[1] is not None)
        if isinstance(self.line, usb_ls.Host):
            sample = (dev[0] or 0, dev[1] or 0) if driven else None
            p, m = self.line.clock(sample) if self.i >= 0 and hasattr(self, "dev") else (0, 1)
        else:                                   # (idle while the device is being set up: the wave starts when that is done)
            p, m = self.line.wave[self.i] if hasattr(self, "dev") and 0 <= self.i < len(self.line.wave) else (0, 1)
        p = dev[0] if dev[0] is not None else p
        m = dev[1] if dev[1] is not None else m
        self.seen.append((p, m, driven))
        return (p << DP) | (m << DM)

    def run(self, extra=40 * BIT):
        while self.i < len(self.line.wave) + extra:
            self.b.run(8)
        return self

    def rx_words(self, sm):
        out = []
        while not self.b.host.rx_empty(sm):
            out.append(self.b.host.get(sm))
        return out

    def answers(self):
        """What the device drove: a list of (first clock, [(D+, D-) per bit time])."""
        out, k = [], 0
        while k < len(self.seen):
            if self.seen[k][2]:
                first = k
                while k < len(self.seen) and self.seen[k][2]:
                    k += 1
                # the device's own bit time is exactly BIT clocks
                edge = next(i for i in range(first, k) if self.seen[i][0])        # the first sync bit: D+ high
                syms = [self.seen[i][:2] for i in range(edge + BIT // 2, k, BIT)]
                out.append((edge, syms))
            k += 1
        return out


def setup_then_data(off, payload, token=("SETUP", ADDR, ENDP), data="DATA0", gap=3, damage=None):
    line = usb_ls.Line(BIT * (1 + off), DP, DM).idle(8)
    line.send(usb_ls.token(*token)).idle(gap)
    packet = usb_ls.data(data, payload)
    if damage is not None:
        packet[damage] ^= 1
    line.send(packet)
    end_of_host = len(line.wave) - round(BIT * (1 + off))        # where the lines go back to idle
    line.idle(30)
    return line, packet, end_of_host


REQUEST = [0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x12, 0x00]       # GET_DESCRIPTOR(device)


@pytest.mark.parametrize("off", [-0.0025, 0.0, 0.0025, 0.01])
@pytest.mark.parametrize("payload", [REQUEST, [0xFF, 0xFF, 0xFF, 0xFF, 0x7E, 0xFD, 0x00, 0xFF]])
def test_a_setup_and_its_data_are_received_and_acknowledged_in_time(payload, off):
    line, packet, end_of_host = setup_then_data(off, payload)
    bus = Bus(line).run()
    words = bus.rx_words(1)
    assert len(words) == 3 and words[2] == token_word("SETUP")   # two words of payload, then its token
    got = [(w >> k) & 1 for w in words[:2] for k in range(32)]
    assert got == packet[8:-16]                                  # stuff bits gone; identifier and CRC not passed on
    (edge, syms), = bus.answers()
    assert syms == usb_ls.symbols(usb_ls.handshake("ACK"))       # sync, ACK, both low twice, idle
    assert 2.0 <= (edge - end_of_host) / BIT <= 6.5              # the answer starts inside the allowed window
    assert bus.b.model.irq & 0x07 == 0 and bus.b.model.vpin_out == 0


def test_an_out_token_with_an_empty_data_packet():
    line, packet, _ = setup_then_data(0.0, [], token=("OUT", ADDR, ENDP), data="DATA1")
    bus = Bus(line).run()
    words = bus.rx_words(1)
    assert words == [token_word("OUT")]                          # nothing but the token: the packet was empty and good
    assert [s for _, s in bus.answers()] == [usb_ls.symbols(usb_ls.handshake("ACK"))]
    m0 = bus.b.model.sm[0]
    assert {m0.y, m0.osr} == {token_word("SETUP"), token_word("OUT")}        # the two constants, in either order


@pytest.mark.parametrize("lead", range(8))
def test_a_packet_may_begin_on_any_clock_of_a_tick_and_end_with_a_long_last_bit(lead):
    """A tick is eight clocks. On one of the eight a packet's first edge is
    seen in the very clock of a tick, and the machine's first wait is over a
    tick early. Each receiver has to get back in step on the second bit, or
    it looks for the end of the packet seven eighths into a bit instead of a
    quarter into the next, and takes a last bit that is 7 clocks too long
    (as a hub may make it) twice. All three receivers: an IN (machine 2
    answers NAK), a SETUP with its data (machines 0 and 1: ACK and the
    request)."""
    line = usb_ls.Line(BIT, DP, DM).idle(8)
    line.send(usb_ls.token("IN", ADDR, ENDP), last_bit=7).idle(40)
    line.send(usb_ls.token("SETUP", ADDR, ENDP), last_bit=7).idle(3).send(usb_ls.data("DATA0", REQUEST), last_bit=7).idle(40)
    line.wave[:0] = [(0, 1)] * lead                     # the same line, begun `lead` clocks later
    bus = Bus(line).run()
    assert [s for _, s in bus.answers()] == [usb_ls.symbols(usb_ls.handshake(n)) for n in ("NAK", "ACK")]
    assert bus.dev.request() == ("SETUP", bytes(REQUEST))


@pytest.mark.parametrize("token", [("SETUP", ADDR ^ 1, ENDP), ("SETUP", ADDR, 1), ("IN", ADDR ^ 0x40, ENDP)])
def test_a_token_for_somebody_else_is_left_alone(token):
    line, _, _ = setup_then_data(0.0, REQUEST, token=token)
    bus = Bus(line).run()
    assert bus.rx_words(0) == [] and bus.rx_words(1) == [] and bus.answers() == []
    m0 = bus.b.model.sm[0]
    assert {m0.y, m0.osr} == {token_word("SETUP"), token_word("OUT")}


@pytest.mark.parametrize("damage", [8, 40, 71, 72, 87])
def test_a_damaged_data_packet_gets_no_answer(damage):
    line, _, _ = setup_then_data(0.0, REQUEST, damage=damage)
    bus = Bus(line).run()
    assert bus.answers() == []
    assert len(bus.rx_words(1)) == 2                             # its words, but no token after them


def test_requests_one_after_the_other_and_the_host_s_own_handshakes_in_between():
    """A bad request, two good ones, with an ACK from the host (as after an
    IN) squeezed in before the last: every packet ends with both lines low,
    and that is where every machine starts again."""
    line = usb_ls.Line(BIT, DP, DM).idle(8)
    bad = usb_ls.data("DATA0", REQUEST)
    bad[30] ^= 1
    line.send(usb_ls.token("SETUP", ADDR, ENDP)).idle(3).send(bad).idle(24)
    line.send(usb_ls.token("SETUP", ADDR, ENDP)).idle(3).send(usb_ls.data("DATA0", REQUEST)).idle(24)
    line.send(usb_ls.handshake("ACK")).idle(3)
    line.send(usb_ls.token("SETUP", ADDR, ENDP)).idle(3).send(usb_ls.data("DATA0", REQUEST[::-1])).idle(24)
    bus = Bus(line)
    marks = 0
    while bus.i < len(line.wave) + 20 * BIT:
        bus.b.run(8)
        if bus.b.model.sm[1].pc == 0:                           # between packets the host empties the FIFO
            marks += bus.rx_words(1)[-1:] == [token_word("SETUP")]
    assert [s for _, s in bus.answers()] == [usb_ls.symbols(usb_ls.handshake("ACK"))] * 2
    assert marks == 2


# ---- the IN machine ---------------------------------------------------------
DESCRIPTOR = [0x12, 0x01, 0x10, 0x01, 0x00, 0x00, 0x00, 0x08]   # the first eight bytes of a device descriptor


def queue_data(bus, name, payload, pause=0, addr=ADDR):
    """What the host library would write to machine 2's TX FIFO for one data
    packet: from the test host's description of a packet, not the driver's."""
    bits = usb_ls.SYNC + usb_ls.pid_bits(name) + [b for byte in payload for b in usb_ls.lsb_first(byte, 8)]
    count = len(bits) - 16 - 2 if payload else 0
    first = [(count >> k) & 1 for k in range(17)] + bits[:15]      # the count, then fifteen bits of sync and identifier
    rest = bits[15:]                                               # the sixteenth, then the payload
    words = [word(rest[i:i + 32]) for i in range(0, len(rest), 32)]
    words.append(token_word("IN", addr))                           # last: the token machine 2 listens for afterwards
    m = bus.b.model.sm[2]                                    # STATUS_N: how many words follow the first
    bus.b.bus.write(R.sm_reg(2, R.SM_EXECCTRL),
                    (m.execctrl & ~(0xF << R.EXECCTRL_STATUS_N_LSB)) | (len(words) << R.EXECCTRL_STATUS_N_LSB))
    bus.b.run(4)
    bus.b.host.put(2, word(first))
    bus.b.run(max(pause, BIT))                               # the FIFO holds four: the first word has to have left it
    for w in words:
        bus.b.host.put(2, w)
        bus.b.run(pause)


def in_token(off=0.0, n=1):
    line = usb_ls.Line(BIT * (1 + off), DP, DM).idle(8)
    ends = []
    for _ in range(n):
        line.send(usb_ls.token("IN", ADDR, ENDP))
        ends.append(len(line.wave) - round(BIT * (1 + off)))
        line.idle(140)
    return line, ends


@pytest.mark.parametrize("off", [-0.0025, 0.0, 0.0025])
def test_an_in_with_nothing_to_send_gets_a_nak(off):
    line, (end,) = in_token(off)
    bus = Bus(line).run()
    (edge, syms), = bus.answers()
    assert syms == usb_ls.symbols(usb_ls.handshake("NAK"))
    assert 2.0 <= (edge - end) / BIT <= 6.5
    assert bus.b.model.irq & 3 == 0 and bus.rx_words(1) == []


@pytest.mark.parametrize("off", [-0.0025, 0.0, 0.0025])
@pytest.mark.parametrize("name,payload", [
    ("DATA1", DESCRIPTOR),
    ("DATA0", [0xFF, 0xFF, 0xFF, 0xFE, 0xFF, 0x7F, 0xFF, 0x3F]),         # stuff bits, in the CRC too
    ("DATA1", []),                                                       # the status stage of a request without data
    ("DATA0", [0xA5]),
    ("DATA1", [0x09, 0x02, 0x22, 0x00]),
])
def test_an_in_with_a_packet_queued_sends_it_with_its_crc(name, payload, off):
    line, (end,) = in_token(off)
    bus = Bus(line)
    queue_data(bus, name, payload)
    bus.run()
    (edge, syms), = bus.answers()
    assert syms == usb_ls.symbols(usb_ls.data(name, payload))            # sync, identifier, payload, CRC16, end
    assert 2.0 <= (edge - end) / BIT <= 6.5
    m = bus.b.model
    assert bus.b.host.tx_empty(2) and m.sm[2].y == token_word("IN") and m.vpin_out == 0 and m.pads_oe & 0xC == 0


def test_a_payload_may_end_in_any_bits():
    """Payloads whose last bits matter: above all the ones that end a run of
    six ones on the very last bit (a last byte of 0xFC, for one), where a
    stuff bit is due between the payload and its CRC. Until December 6 the
    first turn of the CRC went to that stuff bit and the packet came out one
    bit short. And sixty payloads full of ones, of every length."""
    rng = random.Random(6)
    payloads = [before + [last] for before in ([], [0x5A], [0xFF, 0x80, 0x7F])
                for last in (0xFC, 0xFD, 0xFE, 0xFF, 0x7E, 0x3F, 0xF8, 0x00, 0x80, 0xA5)]
    payloads += [[0xFF] * n for n in range(1, 9)]
    payloads += [[rng.choice([0xFF, 0xFF, 0xFC, 0x7F, 0xFE, rng.randrange(256)]) for _ in range(rng.randrange(1, 9))]
                 for _ in range(60)]
    stuffed_at_the_end = 0
    for payload in payloads:
        bits = [b for byte in payload for b in usb_ls.lsb_first(byte, 8)]
        stuffed_at_the_end += len(usb_ls.stuff(bits)) > len(usb_ls.stuff(bits[:-1])) + 1
        line, _ = in_token()
        bus = Bus(line)
        queue_data(bus, "DATA0", payload)
        bus.run()
        answers = bus.answers()
        assert len(answers) == 1 and answers[0][1] == usb_ls.symbols(usb_ls.data("DATA0", payload)), payload
    assert stuffed_at_the_end >= 10                 # the case is in there, more than once


def test_nak_until_the_host_has_queued_a_packet_then_the_packet_then_nak_again():
    line, ends = in_token(n=4)
    bus = Bus(line)
    while bus.i < len(line.wave):
        bus.b.run(8)
        if ends[1] - 40 * BIT < bus.i <= ends[1] - 40 * BIT + 8:           # some time before the second IN
            queue_data(bus, "DATA1", DESCRIPTOR)
            queue_data_done = True
    kinds = [s for _, s in bus.answers()]
    nak = usb_ls.symbols(usb_ls.handshake("NAK"))
    assert kinds == [nak, usb_ls.symbols(usb_ls.data("DATA1", DESCRIPTOR)), nak, nak]


def test_a_packet_half_written_by_the_host_is_not_sent():
    """The host is slow: between two of its FIFO writes a whole IN goes by.
    The device answers NAK until the last word is in."""
    line, ends = in_token(n=6)
    bus = Bus(line)
    bus.b.run(ends[0] - 30 * BIT)
    queue_data(bus, "DATA1", DESCRIPTOR, pause=150 * BIT)                # three words, an IN between each two
    bus.run()
    kinds = [s for _, s in bus.answers()]
    nak = usb_ls.symbols(usb_ls.handshake("NAK"))
    sent = usb_ls.symbols(usb_ls.data("DATA1", DESCRIPTOR))
    assert sent in kinds and set(map(tuple, kinds)) == {tuple(nak), tuple(sent)}
    assert kinds.count(sent) == 1 and kinds.index(sent) >= 2


@pytest.mark.parametrize("pause", [0, 7])
@pytest.mark.parametrize("k", range(-2 * BIT, 37 * BIT, 7))
def test_a_packet_queued_at_any_clock_of_a_token_costs_no_answer(k, pause):
    """The driver hands the device its next packet whenever it gets round to
    it, and that may be while an IN token is on the wires. Whatever the
    clock, that IN is answered: with NAK or with the packet.

    It was not always. A packet never ends on a word, and the driver used
    to make the machine drop the rest of the last word (`out null, 32`,
    written into its instruction register) before queueing the next. An
    instruction from the host that lands on one of the machine's ticks
    takes that tick, the machine read the rest of the token half a bit
    late, and the token got no answer: at one clock in eight of a token.
    The program now drops the rest itself when it has sent. The simulated
    FPGA board found this, when the device was asked for longer answers
    than before (sw/tests/test_usb_panel.py)."""
    first, second = bytes(DESCRIPTOR), bytes([0x28, 0, 0, 0, 0, 1, 4, 0])
    line, ends = in_token(n=4)
    bus = Bus(line, pause=pause)
    bus.dev.queue("DATA1", first)
    at = ends[1] - 35 * BIT + k                 # a token is 35 bit times with its end; this is clock k of the second
    while bus.i < at:
        bus.b.run(1)
    assert bus.dev.sent()                       # the first went out at the first IN
    bus.dev.queue("DATA0", second)
    bus.run()
    kinds = [s for _, s in bus.answers()]
    nak = usb_ls.symbols(usb_ls.handshake("NAK"))
    one, two = usb_ls.symbols(usb_ls.data("DATA1", first)), usb_ls.symbols(usb_ls.data("DATA0", second))
    assert kinds in ([one, two, nak, nak], [one, nak, two, nak]), len(kinds)


@pytest.mark.parametrize("k", range(-24, 24))
def test_a_short_packet_half_written_at_the_moment_of_decision_is_not_sent(k):
    """A packet of up to three bytes is two words. The machine looks at how
    many words wait behind the first, which it takes out of the FIFO as
    soon as it has a tick to do so. If it decides about an IN in that very
    tick, the first word is still in the FIFO and looks like the second:
    the machine began to send, ran out of words in the middle of the
    identifier, and finished when the second arrived, 300 clocks late: a
    packet no host can read. The driver now says "nothing ready" by itself
    until every word is in. The simulated FPGA board found this too: a
    status stage, once. With the true number set before the words, eight of
    these forty-eight clocks lose the packet."""
    line, ends = in_token(n=3)
    bus = Bus(line, pause=300)                  # every register access takes 300 clocks, as over SPI
    at = ends[0] - 310 + k                      # so that the driver's first word lands as the machine decides about the first IN
    while bus.i < at:
        bus.b.run(1)
    bus.dev.queue("DATA1", b"")
    bus.run()
    kinds = [s for _, s in bus.answers()]
    nak, sent = usb_ls.symbols(usb_ls.handshake("NAK")), usb_ls.symbols(usb_ls.data("DATA1", []))
    assert kinds in ([nak, sent, nak], [sent, nak, nak]), [len(x) for x in kinds]


def test_a_whole_control_transfer():
    """GET_DESCRIPTOR as a host does it: SETUP and its request; IN, twice
    before the far side of SPI has the answer ready; the answer; the host's
    ACK; and the status stage, an OUT with an empty packet."""
    line = usb_ls.Line(BIT * 1.0025, DP, DM).idle(8)
    line.send(usb_ls.token("SETUP", ADDR, ENDP)).idle(3).send(usb_ls.data("DATA0", REQUEST)).idle(30)
    for _ in range(3):
        line.send(usb_ls.token("IN", ADDR, ENDP)).idle(130)
    third_in_done = len(line.wave)
    line.wave[third_in_done - 20 * BIT:third_in_done] = []          # the host's ACK comes right after the data
    line.t = float(len(line.wave))
    line.send(usb_ls.handshake("ACK")).idle(6)
    line.send(usb_ls.token("OUT", ADDR, ENDP)).idle(3).send(usb_ls.data("DATA1", [])).idle(30)
    bus = Bus(line)
    request = None
    while bus.i < len(line.wave):
        bus.b.run(8)
        # the host on SPI: when the request has arrived (its token is the
        # third word), take it, and some time later queue the answer
        if request is None and len(bus.b.model.fifo[1].rx) == 3:
            words = bus.rx_words(1)
            assert words[2] == token_word("SETUP")
            request = [(w >> k) & 1 for w in words[:2] for k in range(32)]
            bus.b.host.bus.write(R.IRQ, 1 << UsbDevice.HOLD)             # IRQ: the request is taken, IN may be answered again
            ready_at = bus.i + 260 * BIT
        if request is not None and ready_at is not None and bus.i >= ready_at:
            queue_data(bus, "DATA1", DESCRIPTOR)
            ready_at = None
    assert request == [b for byte in REQUEST for b in usb_ls.lsb_first(byte, 8)]
    ack, nak = (usb_ls.symbols(usb_ls.handshake(n)) for n in ("ACK", "NAK"))
    assert [s for _, s in bus.answers()] == [ack, nak, nak, usb_ls.symbols(usb_ls.data("DATA1", DESCRIPTOR)), ack]
    words = bus.rx_words(1)
    assert words == [token_word("OUT")]                                      # the status stage's empty packet


# ---- with the driver, against a host that reacts ---------------------------
def test_the_driver_s_tokens_are_the_host_s():
    for name in ("SETUP", "OUT", "IN"):
        for addr, endp in ((0, 0), (ADDR, 0), (0x7F, 0), (1, 5)):
            assert usb_device.token_word(name, addr, endp) == token_word(name, addr, endp)


@pytest.mark.parametrize("off", [-0.0025, 0.0, 0.0025])
def test_a_control_read_with_the_driver_and_a_host_that_reacts(off):
    log, got = [], []
    host = usb_ls.Host(usb_ls.control_read(log, REQUEST, ADDR), BIT * (1 + off))
    bus = Bus(host)
    ready_at = None
    while not host.done:
        bus.b.run(64)
        r = bus.dev.request()                       # the far side of SPI, polling now and then
        if r is not None:
            got.append(r)
            if r[0] == "SETUP":
                ready_at = bus.i + 300 * BIT        # it takes its time to find the answer
        if ready_at is not None and bus.i >= ready_at:
            bus.dev.queue("DATA1", bytes(DESCRIPTOR))
            ready_at = None
    r = bus.dev.request()
    got += [r] if r else []
    assert got == [("SETUP", bytes(REQUEST)), ("OUT", b"")]
    kinds = [k for k, _ in log]
    assert kinds[0] == "setup" and kinds[-1] == "status" and kinds.count("in") >= 3
    answers = [a for _, a in log]
    assert answers[0] == usb_ls.handshake("ACK") and answers[-1] == usb_ls.handshake("ACK")
    assert answers[1:-2] == [usb_ls.handshake("NAK")] * (len(answers) - 3)
    assert answers[-2] == usb_ls.data("DATA1", DESCRIPTOR)
    assert all(2.0 <= t <= 6.5 for t in host.turnaround), host.turnaround
    assert bus.dev.sent()


# ---- enumeration ------------------------------------------------------------

DEVICE = bytes([18, 1, 0x10, 0x01, 0xFF, 0, 0, 8, 0x09, 0x12, 0x01, 0x00, 0x00, 0x01, 0, 0, 0, 1])
CONFIGURATION = bytes([9, 2, 18, 0, 1, 1, 0, 0x80, 50,              # one configuration, 100 mA
                       9, 4, 0, 0, 0, 0xFF, 0, 0, 0])               # one interface, vendor class, no endpoints
LANGUAGES = bytes([4, 3, 0x09, 0x04])
NAME = bytes([8, 3]) + "Mim".encode("utf-16-le")                   # exactly one full packet
DESCRIPTORS = {(1, 0): DEVICE, (2, 0): CONFIGURATION, (3, 0): LANGUAGES, (3, 1): NAME}
ENUMERATION = [                                 # what usb_ls.enumerate_device logs when all is well
    ("device, first packet", DEVICE[:8]),       # the rest stays queued and must not come back later
    ("set address", b""),
    ("device, two packets", DEVICE[:16]),
    ("device", DEVICE),
    ("configuration, 9 bytes", CONFIGURATION[:9]),
    ("configuration", CONFIGURATION),
    ("string 0", LANGUAGES),
    ("string 1", NAME),                         # eight bytes, then an empty packet to say that was all
    ("device qualifier", "STALL"),
    ("set feature", "STALL"),
    ("set configuration", b""),
    ("get configuration", b"\x01"),
]


@pytest.mark.parametrize("off,every", [(-0.0025, 64), (0.0025, 64), (0.0, 640), (0.0, 2400)])
def test_a_host_enumerates_the_device(off, every):
    """Reset, descriptors, a new address, a configuration: twelve control
    transfers, two of them for requests the device does not know, two of them left unfinished by the host, with the device's
    side of endpoint 0 run from the far side of SPI by usb_device.Control,
    polled every four, forty or a hundred and fifty bit times (the last is
    slower than a SETUP and the IN after it)."""
    log, events = [], []
    reset = max(100, 3 * every // BIT)              # long enough to be seen at two polls (a real one is 15,000 bit times)
    host = usb_ls.Host(usb_ls.enumerate_device(log, 0x2C, reset_bits=reset), BIT * (1 + off))
    bus = Bus(host, addr=0)
    ep0 = usb_device.Control(bus.dev, DESCRIPTORS)
    while not host.done and bus.i < 400_000:
        bus.b.run(every)
        e = ep0.poll()
        if e is not None and (not events or events[-1] != e or e[0] != "RESET"):
            events.append(e)
    assert host.done and not host.babble
    assert log == ENUMERATION
    assert bus.dev.addr == 0x2C and ep0.configuration == 1
    assert [e[0] for e in events].count("RESET") == 2
    assert all(2.0 <= t <= 6.5 for t in host.turnaround), host.turnaround


@pytest.mark.parametrize("first,last,jitter,seed", [
    (1.44, 7.2, 0.9, 0),        # after a hub: first bit 60 ns long, last bit 300 ns long, every edge up to 75 ns from where the one before puts it
    (-1.44, 7.2, 0.9, 1),       # the same with the first bit 60 ns short
    (-1.44, -0.96, 0.9, 2),     # a host whose end of packet comes 40 ns early
    (0.0, 4.0, 0.0, 1),         # the last bit 167 ns long: seen as ended on time, so the answer comes soonest after the real end
    (0.0, 10.0, 0.0, 3),        # beyond what is allowed: the last bit 417 ns long
    (0.0, 0.0, 1.5, 4),         # beyond what is allowed: edges up to 125 ns from where the one before puts them
])
def test_a_host_enumerates_the_device_on_a_line_as_bad_as_usb_allows(first, last, jitter, seed):
    """The same enumeration with the host's edges moved as the USB 2.0
    tables for low speed allow (7-10, 7-11), in clocks of 42 ns: the width
    of each packet's first bit, the stretch of its last bit before both
    lines go low, and every edge in between off at random. Before the
    receivers were made to get in step on the second bit and the sending
    machine was brought from four ticks a bit to two, a last bit 208 ns
    long or edges 83 ns apart from where they should be lost packets."""
    log = []
    host = usb_ls.Host(usb_ls.enumerate_device(log, 0x2C), BIT * (1 + (0.0025, -0.0025)[seed % 2]),
                       first_bit=first, last_bit=last, jitter=jitter, seed=seed)
    bus = Bus(host, addr=0)
    ep0 = usb_device.Control(bus.dev, DESCRIPTORS)
    while not host.done and bus.i < 400_000:
        bus.b.run(64)
        ep0.poll()
    assert host.done and not host.babble
    assert log == ENUMERATION
    assert bus.dev.addr == 0x2C and ep0.configuration == 1
    assert all(2.0 <= t <= 6.5 for t in host.turnaround), host.turnaround


def test_a_host_enumerates_the_device_through_a_driver_as_slow_as_a_real_one():
    """The driver looks once a millisecond (24,000 clocks), as MicroPython
    over SPI will, and the host keeps the bus alive in between (both lines
    low for two bit times every 1,500).

    A request then begins before the driver has read the end of the one
    before: the OUT that ended that one and the SETUP of this one are both
    in machine 1's RX FIFO, which holds four words. They were six words
    until machine 1 stopped passing on sync, identifier and CRC; the fifth
    stalled it in the middle of the SETUP and the host got no ACK.

    The host uses the new address 3,000 bit times (2 ms) after
    SET_ADDRESS, the least USB allows."""
    log, resets, every = [], 0, 24000
    host = usb_ls.Host(usb_ls.enumerate_device(log, 0x2C, reset_bits=3 * every // BIT, recovery_bits=3000, tries=400),
                       BIT * 1.0025, frame=1500)
    bus = Bus(host, addr=0)
    ep0 = usb_device.Control(bus.dev, DESCRIPTORS)
    was = None
    while not host.done and bus.i < 4_000_000:
        bus.b.run(every)
        e = ep0.poll()
        resets += e == ("RESET",) and was != e
        was = e
        assert len(bus.b.model.fifo[1].rx) <= 4
    assert host.done and not host.babble
    assert log == ENUMERATION and resets == 2
    assert all(2.0 <= t <= 6.5 for t in host.turnaround), host.turnaround


def test_a_host_that_does_not_wait_enumerates_the_device_through_a_driver_at_a_real_one_s_pace():
    """The enumeration once more, with both sides as on the bench. The
    driver: every register access takes 200 us (4,800 clocks; MicroPython
    over SPI), and a millisecond passes between two polls. The host: after a
    NAK it asks again four bit times later, not forty, and it uses the new
    address 2 ms after SET_ADDRESS. So an IN token is on the wires at nearly
    every moment at which the driver does something.

    Written after the first try on a real computer, with the driver as it
    was: this is where that one fails, at the same step as on the bench
    (the first IN at the new address gets no answer)."""
    log, pause, sleep = [], 4800, 24000
    host = usb_ls.Host(usb_ls.enumerate_device(log, 0x15, reset_bits=4 * (sleep + 8 * pause) // BIT, recovery_bits=3000,
                                               tries=5000, gap=4), BIT * 1.0025, frame=1500)
    bus = Bus(host, addr=0, pause=pause)
    ep0 = usb_device.Control(bus.dev, DESCRIPTORS)
    while not host.done and bus.i < 6_000_000:
        bus.b.run(sleep)
        ep0.poll()
    assert host.done and not host.babble
    assert log == ENUMERATION
    assert bus.dev.addr == 0x15 and ep0.configuration == 1
    assert all(2.0 <= t <= 6.5 for t in host.turnaround), host.turnaround


def test_the_new_address_is_answered_with_the_driver_asleep():
    """SET_ADDRESS; the driver queues the empty packet of the status stage
    and is not heard of again. The host finishes the request and, eight bit
    times later, uses the new address: a SETUP (ACK) and an IN (NAK: nothing
    is queued, but the device is there). An IN at the old address gets no
    answer any more.

    Machine 0 was given the new address when the request was read, before
    the status stage. Machine 2 takes it from the last word of the status
    stage's packet, by itself. Until December 8 the driver gave it to
    machine 2 when it saw that the packet had gone: some milliseconds later
    from MicroPython over SPI. The first real computer this was plugged
    into (the owner's, the same day) used the new address sooner than that,
    got no answer to three INs and began again with a bus reset, for as
    long as it was left plugged in."""
    log, cpu = [], {"awake": True}

    def script(h):
        yield from h.idle(8)
        log.append((yield from usb_ls.control(h, 0, [0x00, 5, 0x2C, 0, 0, 0, 0, 0])))
        yield from h.idle(8)
        yield from h.send(usb_ls.token("SETUP", 0x2C, 0))
        yield from h.idle(3)
        yield from h.send(usb_ls.data("DATA0", REQUEST))
        log.append((yield from h.receive()) == usb_ls.handshake("ACK"))
        for addr in (0x2C, 0, 0x2C):
            yield from h.idle(4)
            yield from h.send(usb_ls.token("IN", addr, 0))
            log.append((yield from h.receive()))
        yield from h.idle(20)

    host = usb_ls.Host(script, BIT)
    bus = Bus(host, addr=0)
    ep0 = usb_device.Control(bus.dev, DESCRIPTORS)
    while not host.done and bus.i < 100_000:
        bus.b.run(64)
        if cpu["awake"]:
            ep0.poll()
            cpu["awake"] = bus.dev._next_addr != 0x2C               # asleep from the poll that queued the status stage's packet
    nak = usb_ls.handshake("NAK")
    assert log == [b"", True, nak, None, nak]
    assert bus.b.model.sm[2].y == token_word("IN", 0x2C)
    assert bus.dev.rx_addr == 0x2C and bus.dev.addr == 0            # what the driver knows: it has not looked since
    assert bus.dev.sent() and bus.dev.addr == 0x2C                  # and now it has


def test_a_status_packet_that_is_dropped_leaves_the_address_alone():
    """The host sends SET_ADDRESS and, before the status stage, another
    SETUP at the old address (it may: a SETUP ends whatever came before).
    The driver takes the queued packet back, and its last word, the token
    of the new address, goes with it: IN is answered where it was."""
    bus = Bus(usb_ls.Line(BIT, DP, DM).idle(8))
    bus.dev.queue("DATA1", b"", then_addr=0x2C)
    assert not bus.dev.sent() and bus.dev.cancel() and bus.dev.sent()
    bus.b.run(4 * BIT)
    assert bus.dev.addr == ADDR and bus.b.model.sm[2].y == token_word("IN") and bus.b.model.sm[2].osr_cnt == 32
    line, _ = in_token()
    bus2 = Bus(line)
    bus2.dev.queue("DATA1", b"", then_addr=0x2C)
    bus2.dev.cancel()
    bus2.run()
    assert [s for _, s in bus2.answers()] == [usb_ls.symbols(usb_ls.handshake("NAK"))]


@pytest.mark.parametrize("k,pause", [(k, 0) for k in range(-16, 104, 3)] + [(k, 3) for k in range(14, 42)])
def test_the_address_is_changed_while_a_packet_for_somebody_else_ends(k, pause):
    """Machine 0 moves its two constants around at the end of every packet;
    the driver replaces them at any moment it likes, and takes its time over
    it (`pause` clocks between one register access and the next; with a
    driver that does it all in no time a machine left running while its
    constants are replaced is never caught halfway). Whatever the moment,
    the device must answer SETUP and OUT at the new address afterwards."""
    line = usb_ls.Line(BIT, DP, DM).idle(8).send(usb_ls.token("IN", 0x11, 0))
    end = len(line.wave) - 3 * BIT                       # where both lines go low
    line.idle(60).send(usb_ls.token("SETUP", 0x33, 0)).idle(3).send(usb_ls.data("DATA0", REQUEST)).idle(30)
    line.send(usb_ls.token("OUT", 0x33, 0)).idle(3).send(usb_ls.data("DATA1", [])).idle(30)
    bus = Bus(line, pause=pause)
    while bus.i < end + k:
        bus.b.run(1)
    bus.dev.set_address(0x33)
    bus.run()
    assert [s for _, s in bus.answers()] == [usb_ls.symbols(usb_ls.handshake("ACK"))] * 2
    assert bus.dev.request() == ("SETUP", bytes(REQUEST))


@pytest.mark.parametrize("phase", range(0, 150, 25))
def test_a_read_the_host_ends_early_leaves_nothing_behind(phase):
    """The host goes to the status stage after the first of three packets.
    The second is already queued; it must be gone when the next request
    comes, however late this side looks at that request."""
    log = []

    def script(h):
        yield from h.idle(8)
        log.append((yield from usb_ls.control(h, ADDR, usb_ls.get_descriptor(1, 0, 18), finish_after=1)))
        yield from h.idle(600)
        log.append((yield from usb_ls.control(h, ADDR, usb_ls.get_descriptor(2, 0, 9))))
        yield from h.idle(20)
    host = usb_ls.Host(script, BIT)
    bus = Bus(host)
    ep0 = usb_device.Control(bus.dev, DESCRIPTORS)
    bus.b.run(phase * BIT)
    while not host.done and bus.i < 400_000:
        bus.b.run(150 * BIT)                        # slower than a SETUP and the IN after it
        ep0.poll()
    assert host.done and not host.babble
    assert log == [DEVICE[:8], CONFIGURATION[:9]]


def test_a_setup_holds_back_the_packet_queued_before_it():
    """The host leaves a read after its first packet; the second is queued.
    Then a new SETUP, and IN at once, three times, while this side of SPI
    does nothing at all. The device must say NAK each time (machine 0 has
    raised the flag that machine 2's STATUS looks at), not send the old
    packet; and when this side wakes up, the answer is the new one."""
    log, cpu = [], {"awake": True}

    def script(h):
        yield from h.idle(8)
        log.append((yield from usb_ls.control(h, ADDR, usb_ls.get_descriptor(1, 0, 18), give_up_after=1)))
        yield from h.idle(300)
        cpu["awake"] = False
        yield from h.send(usb_ls.token("SETUP", ADDR, 0))
        yield from h.idle(3)
        yield from h.send(usb_ls.data("DATA0", usb_ls.get_descriptor(2, 0, 9)))
        log.append((yield from h.receive()) == usb_ls.handshake("ACK"))
        for _ in range(3):
            yield from h.idle(4)
            yield from h.send(usb_ls.token("IN", ADDR, 0))
            log.append((yield from h.receive()) == usb_ls.handshake("NAK"))
        cpu["awake"] = True
        log.append((yield from usb_ls._in(h, ADDR, 60, 40)))
        yield from h.idle(20)
    host = usb_ls.Host(script, BIT)
    bus = Bus(host)
    ep0 = usb_device.Control(bus.dev, DESCRIPTORS)
    while not host.done and bus.i < 400_000:
        bus.b.run(64)
        if cpu["awake"]:
            ep0.poll()
    assert host.done and not host.babble
    assert log == [DEVICE[:8], True, True, True, True, ("DATA1", CONFIGURATION[:8])]


def test_a_stall_ends_at_the_next_setup_without_help():
    """STALL for a request the device does not know; then a SETUP and an IN
    at once, with this side of SPI asleep: NAK, not STALL, because machine 0
    lowers the flag itself."""
    log, cpu = [], {"awake": True}

    def script(h):
        yield from h.idle(8)
        log.append((yield from usb_ls.control(h, ADDR, usb_ls.get_descriptor(6, 0, 10))))
        for _ in range(2):                                  # and it stays stalled
            yield from h.idle(20)
            yield from h.send(usb_ls.token("IN", ADDR, 0))
            log.append((yield from h.receive()) == usb_ls.handshake("STALL"))
        yield from h.idle(100)
        cpu["awake"] = False
        yield from h.send(usb_ls.token("SETUP", ADDR, 0))
        yield from h.idle(3)
        yield from h.send(usb_ls.data("DATA0", usb_ls.get_descriptor(1, 0, 8)))
        log.append((yield from h.receive()) == usb_ls.handshake("ACK"))
        yield from h.idle(4)
        yield from h.send(usb_ls.token("IN", ADDR, 0))
        log.append((yield from h.receive()) == usb_ls.handshake("NAK"))
        cpu["awake"] = True
        log.append((yield from usb_ls._in(h, ADDR, 60, 40)))
        yield from h.idle(20)
    host = usb_ls.Host(script, BIT)
    bus = Bus(host)
    ep0 = usb_device.Control(bus.dev, DESCRIPTORS)
    while not host.done and bus.i < 400_000:
        bus.b.run(64)
        if cpu["awake"]:
            ep0.poll()
    assert host.done and not host.babble
    assert log == ["STALL", True, True, True, True, ("DATA1", DEVICE[:8])]
    assert all(2.0 <= t <= 6.5 for t in host.turnaround), host.turnaround


def test_status_held_by_an_irq_flag():
    """SMx_EXTCTRL.STATIRQ: MOV X, STATUS is all-ones while the chosen flag
    is up, whatever the FIFO level; with N = 0 it is the flag alone."""
    from mimic import isa
    from mimic.host import SMConfig
    b = Bench()
    prog = assemble(".program p\n mov x, status\n mov isr, x\n push\n")["p"]
    for flag in (4, 5, 6, 7):
        for n, level, up, want in [(0, 0, 0, 0), (0, 0, 1, 0xFFFFFFFF), (2, 1, 0, 0xFFFFFFFF),
                                   (2, 2, 0, 0), (2, 2, 1, 0xFFFFFFFF)]:
            b.host.set_enabled(1, False)
            c = SMConfig.for_program(prog).set_mov_status(False, n).set_status_irq(flag)
            b.host.load_program(prog, 0)
            b.host.sm_init(0, c)
            b.host.sm_clear_fifos(0, c.shiftctrl)
            b.host.bus.write(R.IRQ, 0xFF)
            if up:
                b.host.bus.write(R.IRQ_FORCE, 1 << flag)
            for _ in range(level):
                b.host.put(0, 0)
            b.host.set_enabled(1)
            b.run(8)
            assert b.host.get(0) == want, (flag, n, level, up)
    # another flag does nothing, and with the option off neither does this one
    b.host.set_enabled(1, False)
    b.host.sm_init(0, SMConfig.for_program(prog).set_mov_status(False, 0).set_status_irq(5))
    b.host.sm_clear_fifos(0, c.shiftctrl)
    b.host.bus.write(R.IRQ, 0xFF)
    b.host.bus.write(R.IRQ_FORCE, 0xFF & ~(1 << 5))
    b.host.set_enabled(1)
    b.run(8)
    assert b.host.get(0) == 0


# ---- telling a bus reset from the ends of packets ------------------------------

def quiet_then(*steps):
    """A host script from (what, bit times) steps: idle, reset, or IN tokens
    to this device a few bit times apart."""
    def script(h):
        for what, n in steps:
            if what == "idle":
                yield from h.idle(n)
            elif what == "reset":
                yield from h.reset(n)
            else:
                for _ in range(n):
                    yield from h.idle(6)
                    yield from h.send(usb_ls.token("IN", ADDR, 0))
                    yield from h.receive()
    return script


@pytest.mark.parametrize("pause", [0, 40, 150, 250, 265, 280, 295, 310, 325, 400])
def test_ends_of_packet_are_not_taken_for_a_reset(pause):
    """The host asks and asks, the device says NAK: both lines are low for
    two bit times at the end of each token and of each NAK, about 24 bit
    times apart, and the driver looks at the pins whenever it likes, with
    register accesses that take from no time to 400 clocks. (The failure
    this is about was found by running the board's script through a
    simulated SPI port: the device took ends of packet for a reset and went
    back to address 0 in the middle of an enumeration. Looking at random
    does not reproduce it; test_three_looks_on_three_ends_of_packet does.)"""
    host = usb_ls.Host(quiet_then(("idle", 8), ("in", 70)), BIT)
    bus = Bus(host, pause=pause)
    looks, k = 0, 0
    while not host.done:
        bus.b.run((5, 11, 3, 17, 7, 23, 13)[k % 7])
        k += 1
        assert not bus.dev.reset_seen(), (pause, bus.i)
        looks += 1
    assert looks > 20 and len(host.turnaround) == 70


def test_three_looks_on_three_ends_of_packet():
    """The case made to order. The driver's looks at the pins are placed,
    to the clock, on ends of packet of a host that asks while the device
    says NAK: the first and second in one end of packet and the third in
    the next; or on three in a row; or with one skipped. Both lines are
    low at every look, and it is still not a reset, because packets ended
    in between."""
    def asking():
        return usb_ls.Host(quiet_then(("idle", 8), ("in", 12)), BIT)
    probe = Bus(asking())
    while not probe.line.done:
        probe.b.run(8)
    low = [s[:2] == (0, 0) for s in probe.seen]
    ends = [i for i in range(1, len(low)) if low[i] and not low[i - 1]]         # the first clock of each
    assert len(ends) >= 24
    for k in range(3, len(ends) - 3, 2):
        for a, b, c in ((k, k, k + 1), (k, k + 1, k + 2), (k, k + 1, k + 3), (k, k + 2, k + 3)):
            bus = Bus(asking())
            when = [ends[a] + 6, ends[b] + (16 if b == a else 6), ends[c] + 6]

            def read(addr, read=bus.b.bus.read, bus=bus, when=when):
                if addr == R.PINS and when:
                    t = when.pop(0)
                    if bus.i < t:
                        bus.b.run(t - bus.i)
                return read(addr)
            bus.b.bus.read = read
            assert not bus.dev.reset_seen(), (a, b, c)
            assert not when, "a look did not find both lines low: the test is not testing what it says"


@pytest.mark.parametrize("pause", [0, 100, 300])
def test_a_reset_is_seen_whenever_the_driver_looks(pause):
    """Both lines low for a hundred bit times, after traffic and before
    more: every look that begins a little after its start and ends before
    its end says reset, and none says so that does not overlap it by at
    least the five bit times the driver waits."""
    host = usb_ls.Host(quiet_then(("idle", 8), ("in", 3), ("idle", 20), ("reset", 100), ("idle", 30), ("in", 3)), BIT)
    bus = Bus(host, pause=pause)
    said, k = [], 0
    while not host.done:
        bus.b.run((5, 11, 3, 17, 7, 23, 13)[k % 7])
        k += 1
        before = bus.i
        said.append((before, bus.i if not bus.dev.reset_seen() else -bus.i))
    low = [i for i, (p, m, _) in enumerate(bus.seen) if (p, m) == (0, 0)]
    start = next(i for i in low if all(bus.seen[j][:2] == (0, 0) for j in range(i, i + 4 * BIT)))
    end = start + 100 * BIT
    for before, after in said:
        if after < 0:
            assert -after >= start + 5 * BIT and before < end, (before, after, start, end)
        elif start + 2 * BIT <= before and after <= end - 2 * BIT:
            raise AssertionError("a look from %d to %d, inside the reset (%d to %d), did not see it" % (before, after, start, end))
    assert any(after < 0 for _, after in said)


def test_keep_alives_are_not_a_reset():
    """An idle bus: both lines low for two bit times, once a millisecond."""
    host = usb_ls.Host(quiet_then(("idle", 9000)), BIT, frame=1500)
    bus = Bus(host, pause=20)
    k, lows = 0, 0
    while not host.done:
        bus.b.run((397, 1201, 89, 2003, 599)[k % 5])
        k += 1
        lows += (bus.b.bus.read(R.PINS) >> DP) & 3 == 0
        assert not bus.dev.reset_seen()
    assert k > 50


def test_a_line_that_never_falls_silent_cannot_fill_the_memory():
    """On the board on December 13 the script was started with the USB
    plug not in the hub. D+ was connected to nothing, the receiver handed
    on a word for every one the driver read, and the driver read until
    the Pico had no memory left. Now a look takes sixteen words at the
    most and keeps no more than that."""
    class Chatter:
        gets = 0

        def rx_empty(self, sm):
            return False

        def get(self, sm):
            self.gets += 1
            return 0x12345678 + self.gets

    dev = object.__new__(usb_device.UsbDevice)
    dev.host, dev.rx_addr = Chatter(), 0
    for look in range(1, 51):
        assert dev.request() is None
        assert dev.host.gets == look * dev.MOST and len(dev._pending) == dev.MOST
    # a request is three words; what the limit keeps is far more than one
    assert dev.MOST >= 4 * 3
