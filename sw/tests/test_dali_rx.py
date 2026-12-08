"""DALI, both sides of the bus. dali_rx.pio follows the change in the middle
of every bit and lets the stall watchdog end the frame, so one program
receives commands (16 bits, DALI-2: 24) and answers (8). dali.pio sends all
three. The other end is modelled here from the protocol's definition, is
the chip's own programs, and is read by sigrok's decoder."""
import pytest

import sigrok
from mimic.asm import assemble
from mimic.drivers.dali import (BROADCAST, OFF, QUERY_ACTUAL_LEVEL, QUERY_GEAR_PRESENT, QUERY_STATUS,
                                RECALL_MAX_LEVEL, RECALL_MIN_LEVEL, YES, DaliController, DaliLamp, DaliRx, DaliTx,
                                address_byte, frame, word)
from sigrok import decode
from test_modbus import Line
from util import EXAMPLES, Bench

needs_sigrok = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
PROGS = dict(assemble((EXAMPLES / "dali.pio").read_text()), **assemble((EXAMPLES / "dali_rx.pio").read_text()))
DIV, HALF = 4, 32                        # four clocks a tick, eight ticks half a bit
PIN = 1
COMMANDS = [(0xFF, 0x00), (0x03, 0xFE), (0xA5, 0x5A), (0x00, 0x90), (0xFE, 0xFF), (0x01, 0x01)]
MS = 19.2 * DIV                          # clocks in a millisecond: a tick is 1/19,200 s


def send(line, value, bits, half=HALF, rest=4.0):
    """A start bit and `bits` bits, most significant first, then the line
    at rest for `rest` bit times."""
    for bit in [1] + [(value >> k) & 1 for k in range(bits - 1, -1, -1)]:
        line.samples += [1 - bit] * half + [bit] * half
    line.samples += [1] * int(rest * 2 * half)


def command(line, address, data, half=HALF, rest=4.0):
    send(line, address << 8 | data, 16, half, rest)


def lamp():
    line = Line()
    b = Bench(pads=lambda: line.level() << PIN)
    rx = DaliRx(b.host, 0, PROGS["dali_rx"], PIN, DIV)
    line.quiet(10)
    return b, line, rx


def hear(b, line, rx, what="poll"):
    got = []
    while line.left() > 0:
        b.run(64)
        got += getattr(rx, what)()
    b.run(400)
    return got + getattr(rx, what)()


# ---- the receiver ----------------------------------------------------------------------
def test_commands_arrive():
    b, line, rx = lamp()
    for address, data in COMMANDS:
        command(line, address, data)
    assert hear(b, line, rx) == COMMANDS


def test_the_length_of_a_frame_is_what_arrived():
    """Nothing in a frame says how long it is. The receiver gives the bits
    it saw before the line came to rest, and how many."""
    b, line, rx = lamp()
    sent = [(0xA55A, 16), (0x3C, 8), (0xFF, 8), (0x00, 8), (0x123456, 24), (0x0000, 16), (0xFFFFFF, 24),
            (0x000000, 24), (0x81, 8)]
    for value, bits in sent:
        send(line, value, bits)
    assert hear(b, line, rx, "frames") == sent


def test_the_word_and_its_reading():
    assert frame(0x1A55A) == (0xA55A, 16) and frame(0x13C) == (0x3C, 8) and frame(0x100) == (0, 8)
    assert frame(0x1000000) == (0, 24) and frame(0) == (0, 0) and frame(1) == (0, 0)
    assert word(0xA55A, 16) == 16 << 25 | 0x1A55A << 8
    assert word(0x3C, 8, rest=3) == 2 << 30 | 8 << 25 | 0x13C << 16
    assert word(0x123456, 24, rest=4) == 3 << 30 | 24 << 25 | 0x1123456


def test_two_bit_times_of_rest_are_enough():
    b, line, rx = lamp()
    for address, data in COMMANDS:
        command(line, address, data, rest=2.0)               # the least the protocol allows
    assert hear(b, line, rx) == COMMANDS


@pytest.mark.parametrize("half", [26, 27, 28, 29, 31, 33, 35, 38, 42, 46])
def test_the_sender_s_clock_may_be_off(half):
    """DALI allows ten percent. The program follows the change in the
    middle of every bit, so the error does not add up over the frame: with
    32 clocks for half a bit here, senders from 26 (19% fast) to 46 (44%
    slow) are read. (25 and 47 are not.)"""
    b, line, rx = lamp()
    sent = [(a << 8 | d, 16) for a, d in COMMANDS] + [(0x5A, 8), (0xC3A55A, 24)]
    for value, bits in sent:
        send(line, value, bits, half=half)
    assert hear(b, line, rx, "frames") == sent


def test_a_command_may_begin_at_any_moment():
    """While the line rests the stall watchdog goes round, every 17 ticks
    or so, and sends the program back to its wait. A command that begins
    just then must not be missed: tried for every clock of two rounds."""
    for extra in range(0, 160):
        b, line, rx = lamp()
        line.samples += [1] * extra
        command(line, 0xA5, 0x5A)
        command(line, 0x12, 0x34, rest=2.0)
        assert hear(b, line, rx) == [(0xA5, 0x5A), (0x12, 0x34)], extra


def test_what_is_not_a_frame_is_one_word():
    b, line, rx = lamp()
    line.samples += [0] * (5 * HALF) + [1] * (40 * HALF)     # the line pulled low for a while
    command(line, 0x12, 0x34)
    assert hear(b, line, rx, "frames") == [(0, 0), (0x1234, 16)]


def test_a_command_cut_short_has_the_wrong_length():
    b, line, rx = lamp()
    command(line, 0xA5, 0x5A)
    line.samples = line.samples[:-(8 * HALF + 10 * HALF)] + [1] * (20 * HALF)    # the last five bits never come
    command(line, 0x12, 0x34)
    assert hear(b, line, rx, "frames") == [(0xA55A >> 5, 11), (0x1234, 16)]
    b, line, rx = lamp()
    command(line, 0xA5, 0x5A)
    line.samples = line.samples[:-(8 * HALF + 10 * HALF)] + [1] * (20 * HALF)
    command(line, 0x12, 0x34)
    assert hear(b, line, rx) == [None, (0x12, 0x34)]


def test_a_line_stuck_low_is_one_event_not_a_flood():
    b, line, rx = lamp()
    line.samples += [0] * 20000 + [1] * 2000
    command(line, 0x12, 0x34)
    assert hear(b, line, rx) == [None, (0x12, 0x34)]
    b, line, rx = lamp()
    command(line, 0xA5, 0x5A, rest=0)
    line.samples = line.samples[:-5 * HALF] + [0] * 20000 + [1] * 2000         # stuck in the middle of a command
    command(line, 0x12, 0x34)
    got = hear(b, line, rx, "frames")
    assert len(got) == 2 and got[0][1] not in (8, 16, 24) and got[1] == (0x1234, 16)


@pytest.mark.parametrize("bits", [25, 26, 27, 31, 32, 33, 40, 41, 42, 48, 49, 50, 57, 100])
def test_something_too_long_is_one_word_and_not_a_frame(bits):
    """After 25 bits the program takes nothing more in and only follows the
    line until it rests. However long the burst, and wherever it ends, the
    host gets one word, whose length is not a frame's; the command after it
    arrives."""
    for value in (0, (1 << bits) - 1, 0x5A5A5A5A5A5A5A5A5A5A5A5A5A5A & ((1 << bits) - 1), 1 << (bits - 17)):
        b, line, rx = lamp()
        send(line, value, bits)
        command(line, 0x12, 0x34)
        got = hear(b, line, rx, "frames")
        assert len(got) == 2 and got[0][1] in (25, 26) and got[1] == (0x1234, 16), (bits, value, got)


def test_a_line_at_rest_says_nothing():
    b, line, rx = lamp()
    b.run(20000)
    assert rx.frames() == []


# ---- the sender ------------------------------------------------------------------------
def test_the_chip_s_own_sender_is_heard():
    a = Bench()
    tx = DaliTx(a.host, 0, PROGS["dali_tx"], 0, DIV)
    a.run(100)
    mark = len(a.out)
    for address, data in COMMANDS:
        tx.send(address, data)
    tx.answer(0x5A)
    tx.send24(0xC3A55A)
    tx.send24(0x000000, rest=4)
    tx.answer(0xFF)
    a.run((len(COMMANDS) + 4) * 40 * 64 + 2000)
    b, line, rx = lamp()
    line.samples += a.wave(0)[mark:]
    assert hear(b, line, rx, "frames") == [(x << 8 | y, 16) for x, y in COMMANDS] + [(0x5A, 8), (0xC3A55A, 24),
                                                                                      (0, 24), (0xFF, 8)]


@pytest.mark.parametrize("rest", [1, 2, 3, 4])
def test_the_rest_before_a_frame_is_the_program_s(rest):
    """Two frames queued at once: the line stays high between them for
    `rest` times two bit times, and six ticks for the instructions around."""
    a = Bench()
    tx = DaliTx(a.host, 0, PROGS["dali_tx"], 0, DIV)
    a.run(100)
    mark = len(a.out)
    a.host.put(0, word(0x1234, 16))                           # ends in a 0: low in its last half
    a.host.put(0, word(0x56, 8, rest))
    a.run(4000)
    wave = a.wave(0)[mark:]
    end = wave.index(0) + 34 * HALF
    assert wave[end - HALF:end] == [0] * HALF and wave[end] == 1
    assert wave[end:].index(0) == (32 * rest + 6) * DIV


# ---- the lamp --------------------------------------------------------------------------
RX, TX = 1, 0


def a_lamp(address=5):
    """A lamp on a bus whose other end is scripted: the line is low when
    either end pulls it low."""
    line = Line()
    b = Bench()
    b._pads = lambda: (line.level() & (b.out[-1] >> TX if b.out else 1) & 1) << RX
    lamp = DaliLamp(b.host, PROGS, RX, TX, DIV, address=address)
    line.quiet(10)
    return b, line, lamp


def serve(b, line, lamp, step=16, after=4000):
    got = []
    while line.left() > -after:
        b.run(step)
        line.at += 0 if line.left() > 0 else step            # time after the script has ended
        got += lamp.poll()
    return got


def test_the_lamp_obeys():
    b, line, lamp = a_lamp(address=5)
    assert lamp.level == 254
    steps = [((address_byte(5, 0), 100), 100), ((address_byte(5, 1), OFF), 0), ((address_byte(5, 1), RECALL_MAX_LEVEL), 254),
             ((address_byte(6, 0), 7), 254),                               # another lamp's
             ((address_byte(BROADCAST, 0), 33), 33), ((address_byte(5, 0), 0xFF), 33),
             ((address_byte(BROADCAST, 1), RECALL_MIN_LEVEL), 1), ((address_byte(5, 0), 0), 0)]
    for (first, data), level in steps:
        command(line, first, data, rest=12)
        serve(b, line, lamp, after=0)
        assert lamp.level == level, (hex(first), data)
    assert set(b.wave(TX)[200:]) == {1}                                    # and it never spoke


def answers(b, mark):
    """The lamp's frames as (first fall, bits): read from its pin by the
    protocol's definition, half a bit at a time."""
    wave, out, k = b.wave(TX), [], mark
    while 0 in wave[k:]:
        first = k = wave.index(0, k)
        bits = []
        while True:
            a, c = wave[k + HALF // 2], wave[k + HALF + HALF // 2]
            if a == c:
                break
            assert wave[k:k + HALF] == [a] * HALF and wave[k + HALF:k + 2 * HALF] == [c] * HALF
            bits.append(c)
            k += 2 * HALF
        assert bits[0] == 1 and wave[k:k + 4 * HALF] == [1] * (4 * HALF)   # two bit times of rest after it
        out.append((first, bits[1:]))
    return out


@pytest.mark.parametrize("step", [1, 16, 64, 128, 256])
def test_the_lamp_answers_in_time(step):
    """An answer must begin 5.5 to 10.5 ms after the command. The program
    keeps the least time; `step` is how often the host looks, in clocks:
    256 is 3.3 ms. Tried for commands ending in a 1 and in a 0, and with
    the host's look falling at different moments."""
    for query, level in ((QUERY_ACTUAL_LEVEL, 0xA7), (QUERY_GEAR_PRESENT, None), (QUERY_STATUS, 100), (QUERY_STATUS, 0)):
        for shift in range(0, step, max(1, step // 4)):
            b, line, lamp = a_lamp(address=5)
            if level is not None:
                lamp.level = level
            line.samples += [1] * shift
            command(line, address_byte(5, 1), query, rest=0)
            end = len(line.samples) - (HALF if query & 1 else 0)           # the last rise: a 1 rises in its middle
            end += len(b.out)
            mark = len(b.out)
            serve(b, line, lamp, step=step)
            (first, bits), = answers(b, mark)
            want = {QUERY_ACTUAL_LEVEL: level, QUERY_GEAR_PRESENT: YES, QUERY_STATUS: 4 if level else 0}[query]
            assert bits == [(want >> k) & 1 for k in range(7, -1, -1)]
            assert 5.5 * MS <= first - end <= 10.5 * MS, (step, shift, (first - end) / MS)


def test_the_lamp_is_silent_when_not_asked():
    b, line, lamp = a_lamp(address=5)
    for first, data in ((address_byte(6, 1), QUERY_ACTUAL_LEVEL), (address_byte(5, 0), QUERY_ACTUAL_LEVEL),
                        (address_byte(5, 1), 0xFE)):
        command(line, first, data, rest=30)
    send(line, QUERY_ACTUAL_LEVEL, 8, rest=30)                             # an answer of somebody else
    send(line, address_byte(5, 1) << 16 | QUERY_ACTUAL_LEVEL << 8, 24, rest=30)   # a DALI-2 frame
    serve(b, line, lamp)
    assert set(b.wave(TX)[200:]) == {1}


@needs_sigrok
def test_question_and_answer_read_by_sigrok():
    b, line, lamp = a_lamp(address=5)
    lamp.level = 0x9C
    mark = len(b.out)
    command(line, address_byte(5, 1), QUERY_ACTUAL_LEVEL, rest=40)
    command(line, address_byte(5, 1), QUERY_GEAR_PRESENT, rest=40)
    serve(b, line, lamp)
    bus = [(v >> RX) & 1 for v in b.inp[mark:]]                            # the wire: both ends on it
    out = decode(bus, 76_800, "dali:dali=0", "dali=raw", channels=1, idle=1, lead=200, repeat=4)
    assert [x for x in out if x.startswith(("Raw", "Reply"))] == [
        "Raw data: 0B", "Raw data: A0", "Reply: 9C", "Raw data: 0B", "Raw data: 91", "Reply: FF"], out


# ---- controller and lamp, one chip playing both ----------------------------------------
def test_a_controller_asks_and_a_lamp_answers():
    """Machines 0 and 1 are a controller, 2 and 3 a lamp, and the test's
    wire joins them: low when either pulls low."""
    b = Bench()
    wire = lambda: (b.out[-1] & (b.out[-1] >> 2) & 1) if b.out else 1
    b._pads = lambda: wire() << 1 | wire() << 3
    lamp = DaliLamp(b.host, PROGS, 3, 2, DIV, address=9, rx_sm=2, tx_sm=3)
    bus = DaliController(b.host, PROGS, 1, 0, DIV, rx_sm=0, tx_sm=1)
    b.run(400)

    def wait():
        b.run(64)
        lamp.poll()

    assert bus.query(9, QUERY_GEAR_PRESENT, wait) == YES
    assert bus.query(9, QUERY_ACTUAL_LEVEL, wait) == 254
    bus.level(9, 77)
    assert bus.query(9, QUERY_ACTUAL_LEVEL, wait) == 77
    assert bus.query(9, QUERY_STATUS, wait) == 4
    bus.command(BROADCAST, OFF)
    assert bus.query(9, QUERY_ACTUAL_LEVEL, wait) == 0
    assert bus.query(9, QUERY_STATUS, wait) == 0
    assert bus.query(10, QUERY_GEAR_PRESENT, wait) is None      # nobody has that address
    assert bus.query(9, QUERY_GEAR_PRESENT, wait) == YES
    assert bus.garbled == 0 and bus.sent == []
    mark = len(b.out)
    assert bus.query(10, QUERY_GEAR_PRESENT, wait) is None                 # "nobody" is decided by the bus's own time:
    wave = b.wave(0)[mark:]
    quiet = (wave[::-1].index(0) + 1) / MS                                 # ... so long after the question's last rise,
    assert 10.5 < quiet < 20, quiet                                        # later than any answer may begin
    with pytest.raises(TimeoutError):
        dead = DaliController(Bench().host, PROGS, 1, 0, DIV)              # a bus that does not carry our question
        dead.query(9, QUERY_GEAR_PRESENT, tries=500)
    for level in (1, 128, 253, 254):                                       # commands one behind the other
        bus.level(9, level)
        bus.level(BROADCAST, 0xFF)
        assert bus.query(9, QUERY_ACTUAL_LEVEL, wait) == level
    assert bus.garbled == 0 and bus.sent == []
