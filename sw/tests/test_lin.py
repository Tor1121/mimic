"""LIN, listening and answering: lin_rx.pio finds breaks by their stop bit
and the end of a frame by the stall watchdog; a node made of it and a UART
transmitter answers the headers it owns. The master is modelled here from
the protocol's definition; sigrok's LIN decoder reads the bus."""
import pytest

import sigrok
from mimic.asm import assemble
from mimic.drivers.lin import BREAK, QUIET, LinNode, LinRx, checksum, pid
from sigrok import decode
from test_modbus import Line
from test_more_protocols import LIN_FRAMES, lin_bench, lin_bytes, lin_checksum, lin_frame, lin_pid
from util import EXAMPLES, Bench, example

needs_sigrok = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
PROGS = dict(assemble((EXAMPLES / "lin_rx.pio").read_text()), uart_tx=example("uart_tx"))
DIV, BIT = 4, 32
RX, TX = 1, 0


def header(line, ident, bit=BIT, brk=13):
    line.samples += [0] * (brk * bit) + [1] * bit
    line.byte(0x55, bit)
    line.byte(pid(ident), bit)


def whole(line, ident, data, bit=BIT, cks=None, enhanced=True):
    header(line, ident, bit)
    for value in list(data) + [checksum(data, ident if enhanced else None) if cks is None else cks]:
        line.byte(value, bit)


class Bus:
    """One wire: low if the master or the node pulls it low."""

    def __init__(self):
        self.line, self.b, self.seen = Line(), None, []

    def level(self):
        ours = (self.b.out[-1] >> TX) & 1 if self.b is not None and self.b.out else 1
        self.seen.append(self.line.level() & ours)
        return self.seen[-1] << RX


def node(**how):
    bus = Bus()
    b = bus.b = Bench(pads=bus.level)
    n = LinNode(b.host, PROGS, RX, TX, DIV, **how)
    bus.line.quiet(20)
    return b, bus, n


def hear(b, bus, n, after=2000):        # (the quiet that ends a frame is 1,024 clocks)
    got = []
    while bus.line.left() > 0:
        b.run(32)
        got += n.poll()
    for _ in range(after // 32 + 1):
        b.run(32)
        got += n.poll()
    return got


def test_the_helpers_agree_with_the_ones_written_for_the_sender():
    for ident in range(64):
        assert pid(ident) == lin_pid(ident)
        assert checksum([1, 200, 99, 255], ident) == lin_checksum([1, 200, 99, 255], None if ident >= 0x3C else lin_pid(ident))
    assert checksum([0x4A, 0x55, 0x93, 0xE5]) == 0xE6                 # the example of the LIN specification


def test_every_frame_on_the_bus_is_heard():
    b, bus, n = node()
    for ident, data in LIN_FRAMES:
        whole(bus.line, ident, data)                                  # back to back: the next break ends a frame
    bus.line.quiet(40)
    whole(bus.line, 0x2A, [9])
    assert hear(b, bus, n) == [(i, bytes(d), True) for i, d in LIN_FRAMES] + [(0x2A, bytes([9]), True)]


def test_the_words_the_program_sends():
    line = Line()
    b = Bench(pads=lambda: line.level() << RX)
    rx = LinRx(b.host, 0, PROGS["lin_rx"], RX, DIV)
    line.quiet(20)
    whole(line, 0x11, [0xA5])
    line.quiet(40)
    events = []
    while line.left() > 0:
        b.run(32)
        events += rx.events()
    assert events == [("byte", 0), ("break",), ("byte", 0x55), ("byte", pid(0x11)), ("byte", 0xA5),
                      ("byte", checksum([0xA5], 0x11)), ("quiet",)]
    assert (BREAK, QUIET) == (0x7FFFFFFF, 0xFFFFFFFF)


def test_what_is_wrong_is_marked():
    b, bus, n = node()
    whole(bus.line, 0x11, [1, 2, 3], cks=0x00)                        # a wrong checksum
    bus.line.quiet(40)
    header(bus.line, 0x11)                                            # an identifier with a wrong parity bit
    bus.line.samples = bus.line.samples[:-10 * BIT]
    bus.line.byte(pid(0x11) ^ 0x80)
    for value in [7, checksum([7], 0x11)]:
        bus.line.byte(value)
    bus.line.quiet(40)
    whole(bus.line, 0x12, [5, 6], enhanced=False)                     # a classic checksum where the enhanced one is due
    bus.line.quiet(40)
    whole(bus.line, 0x12, [5, 6])
    assert hear(b, bus, n) == [(0x11, bytes([1, 2, 3]), False), (0x11, bytes([7]), False),
                               (0x12, bytes([5, 6]), False), (0x12, bytes([5, 6]), True)]


def test_a_quiet_line_says_nothing():
    b, bus, n = node()
    b.run(20000)                                                      # the watchdog fires many times in this
    assert b.host.rx_level(0) == 0                                    # not a word, not even "quiet"
    assert n.poll() == []


@pytest.mark.parametrize("bit", [31, 33])
def test_the_master_s_clock_may_be_three_percent_off(bit):
    b, bus, n = node()
    for ident, data in LIN_FRAMES:
        whole(bus.line, ident, data, bit=bit)
        bus.line.quiet(40)
    assert hear(b, bus, n) == [(i, bytes(d), True) for i, d in LIN_FRAMES]


def test_the_chip_s_own_master_is_heard():
    """lin.pio on one chip sends the frames; lin_rx.pio on another hears them."""
    a = lin_bench()
    mark = len(a.out)
    for ident, data in LIN_FRAMES:
        lin_frame(a, ident, data)
    a.run(len(LIN_FRAMES) * 12 * 10 * BIT + 4000)
    b, bus, n = node()
    bus.line.samples = [1] * 640 + a.wave(0)[mark:]
    assert hear(b, bus, n) == [(i, bytes(d), True) for i, d in LIN_FRAMES]
    assert lin_bytes(0x11, [1])[0] == 0x55


def answered():
    b, bus, n = node()
    n.publish[0x11] = bytes([0xDE, 0xAD, 0xBE, 0xEF])
    n.publish[0x3C] = bytes([1, 2, 3, 4, 5, 6, 7, 8])
    for ident in (0x11, 0x22, 0x3C):                                  # 0x22 is nobody's: no answer
        header(bus.line, ident)
        bus.line.quiet(110)                                           # room for nine bytes of answer
    got = hear(b, bus, n)
    return got, bus


def test_the_node_answers_the_headers_it_owns():
    got, bus = answered()
    assert got == [(0x11, bytes([0xDE, 0xAD, 0xBE, 0xEF]), True), (0x22, b"", False),      # a header nobody answered
                   (0x3C, bytes(range(1, 9)), True)]


@needs_sigrok
def test_header_and_answer_on_one_wire_read_by_sigrok():
    _, bus = answered()
    out = decode(bus.seen + [0] * 14 * BIT + [1] * 64, 1_000_000, "uart:rx=0:baudrate=31250,lin:version=2", "lin",
                 channels=1, idle=1, lead=200)
    text = " / ".join(out)
    assert "ID: 11" in text and "DE" in text and "EF" in text and "Checksum invalid" not in text.split("ID: 3C")[0], text


def test_checksum_fields_before_classic_fallback():
    with pytest.raises(ValueError, match="identifier.*63"):
        checksum([0], 64)
    with pytest.raises(ValueError, match="byte.*255"):
        checksum([1, 256])
