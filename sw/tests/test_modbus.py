"""Modbus RTU, both ways: the receiving program with the CRC unit as judge
and the stall watchdog as the end of a frame, and a Modbus device made of
the receiver and the transmitter. The other end of the line is modelled
here from the protocol's definition; sigrok's decoder reads the answers."""
import pytest

import sigrok
from mimic.asm import assemble
from mimic.drivers.modbus import BAD, GOOD, ModbusDevice, ModbusRx, ModbusTx
from sigrok import decode
from util import EXAMPLES, Bench, decode_uart

needs_sigrok = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
PROGS = dict(assemble((EXAMPLES / "modbus.pio").read_text()), **assemble((EXAMPLES / "modbus_rx.pio").read_text()))
DIV, BIT = 4, 32                         # four clocks a tick, eight ticks a bit
RX, TX = 1, 0


def crc16(data):
    """CRC-16/MODBUS from its definition, for the other end of the line."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return bytes([crc & 0xFF, crc >> 8])


class Line:
    """What the other end sends, a level a clock; high when it has nothing."""

    def __init__(self):
        self.samples, self.at = [], 0

    def level(self):
        if self.at >= len(self.samples):
            return 1                                   # at rest when everything has been said
        self.at += 1
        return self.samples[self.at - 1]

    def quiet(self, bits, bit=BIT):
        self.samples += [1] * int(bits * bit)

    def byte(self, value, bit=BIT):
        for k in range(10):
            level = 0 if k == 0 else 1 if k == 9 else (value >> (k - 1)) & 1
            n = int(round((len(self.samples) % 1 + bit)))        # whole clocks
            self.samples += [level] * n

    def frame(self, payload, crc=None, gap=0.0, bit=BIT):
        """A frame, then four bytes of quiet. gap: quiet between its bytes, in bytes."""
        for value in payload + (crc16(payload) if crc is None else crc):
            self.byte(value, bit)
            self.quiet(10 * gap, bit)
        self.quiet(40 - 10 * gap, bit)

    def left(self):
        return len(self.samples) - self.at


def receiver():
    line = Line()
    b = Bench(pads=lambda: line.level() << RX)
    rx = ModbusRx(b.host, 0, PROGS["modbus_rx"], RX, DIV)
    return b, line, rx


def hear(b, line, rx):
    """Run until the line has said everything; the frames the driver got."""
    got = []
    while line.left() > 0:
        b.run(64)
        got += rx.poll()
    b.run(400)
    return got + rx.poll()


FRAMES = [bytes([0x01, 0x03, 0x00, 0x00, 0x00, 0x02]),
          bytes([0x11, 0x06, 0x00, 0x01, 0x00, 0x03]),
          bytes([0xF7, 0x10, 0x00, 0x10, 0x00, 0x02, 0x04, 0xDE, 0xAD, 0xBE, 0xEF]),
          bytes([0x00]), bytes(range(40))]


def test_frames_arrive_with_the_chip_s_verdict():
    b, line, rx = receiver()
    line.quiet(20)
    for f in FRAMES:
        line.frame(f)
    assert hear(b, line, rx) == [(f, True) for f in FRAMES]


def test_the_words_the_program_sends():
    b, line, rx = receiver()
    line.quiet(20)
    line.frame(FRAMES[0])
    words = []
    while line.left() > 0:
        b.run(64)
        words += [b.host.get(0) for _ in range(b.host.rx_level(0))]
    assert words == [v << 24 for v in FRAMES[0] + crc16(FRAMES[0])] + [GOOD]


def test_a_damaged_frame_is_marked_and_the_next_one_is_good():
    for where in range(8):                                   # any byte, the CRC's own among them
        b, line, rx = receiver()
        line.quiet(20)
        f = FRAMES[0] + crc16(FRAMES[0])
        hurt = bytearray(f)
        hurt[where] ^= 0x10
        line.frame(bytes(hurt[:-2]), crc=bytes(hurt[-2:]))
        line.frame(FRAMES[1])
        assert hear(b, line, rx) == [(bytes(hurt[:-2]), False), (FRAMES[1], True)]
    words = BAD, GOOD
    assert words[0] != words[1]


def test_an_idle_line_says_nothing():
    b, line, rx = receiver()
    b.run(20000)                                             # sixty bytes of quiet: the watchdog fires many times
    assert b.host.rx_level(0) == 0
    line.at = 0
    line.frame(FRAMES[1])
    assert hear(b, line, rx) == [(FRAMES[1], True)]


def test_what_ends_a_frame():
    """A pause of one and a half bytes inside a frame is allowed and does
    not end it; three and a half bytes of quiet do."""
    b, line, rx = receiver()
    line.quiet(20)
    line.frame(FRAMES[2], gap=1.5)
    assert hear(b, line, rx) == [(FRAMES[2], True)]
    b, line, rx = receiver()
    line.quiet(20)
    half = len(FRAMES[2]) // 2
    for value in FRAMES[2][:half]:
        line.byte(value)
    line.quiet(35)
    for value in FRAMES[2][half:] + crc16(FRAMES[2]):
        line.byte(value)
    line.quiet(40)
    got = hear(b, line, rx)
    assert len(got) == 2 and not got[0][1] and not got[1][1]


@pytest.mark.parametrize("bit", [31, 32, 33])
def test_the_other_end_s_clock_may_be_three_percent_off(bit):
    b, line, rx = receiver()
    line.quiet(20)
    for f in FRAMES[:3]:
        line.frame(f, bit=bit)
    assert hear(b, line, rx) == [(f, True) for f in FRAMES[:3]]


def test_the_chip_s_own_transmitter_is_read_by_its_receiver():
    """One chip sends (modbus.pio, CRC made by the unit), another receives
    (CRC checked by the unit): no CRC is computed by any program here."""
    a = Bench()
    tx = ModbusTx(a.host, 0, PROGS["modbus_tx"], TX, DIV)
    a.run(100)
    mark = len(a.out)
    for f in FRAMES[:3]:
        tx.send(f)
        while not tx.idle():
            a.run(16)
        a.run(40 * BIT)
    b, line, rx = receiver()
    line.samples = [1] * 640 + a.wave(TX)[mark:]
    assert hear(b, line, rx) == [(f, True) for f in FRAMES[:3]]


# ---- a Modbus device ---------------------------------------------------------------
def device(address=0x11):
    line = Line()
    b = Bench(pads=lambda: line.level() << RX)
    dev = ModbusDevice(b.host, PROGS, RX, TX, DIV, address=address)
    dev.wait = lambda: b.run(16)
    return b, line, dev


def ask(b, line, dev, payload, **how):
    """Send a request; the bytes that come back on the device's line."""
    mark = len(b.out)
    line.samples, line.at = [], 0
    line.quiet(20)
    line.frame(payload, **how)
    while line.left() > 0:
        b.run(64)
        dev.poll()
    for _ in range(40):
        b.run(64)
        dev.poll()
    return bytes(decode_uart([1] + b.wave(TX)[mark:] + [1] * 400, BIT)), b.wave(TX)[mark:]


def test_the_device_answers_reads_and_writes():
    b, line, dev = device()
    dev.registers[0:3] = [0x1234, 0xBEEF, 7]
    reply, _ = ask(b, line, dev, bytes([0x11, 3, 0, 0, 0, 3]))
    body = bytes([0x11, 3, 6, 0x12, 0x34, 0xBE, 0xEF, 0, 7])
    assert reply == body + crc16(body)
    write = bytes([0x11, 6, 0, 2, 0xCA, 0xFE])
    reply, _ = ask(b, line, dev, write)
    assert reply == write + crc16(write) and dev.registers[2] == 0xCAFE
    reply, _ = ask(b, line, dev, bytes([0x11, 3, 0, 2, 0, 1]))
    body = bytes([0x11, 3, 2, 0xCA, 0xFE])
    assert reply == body + crc16(body)


def test_the_device_is_silent_when_it_should_be():
    b, line, dev = device()
    assert ask(b, line, dev, bytes([0x12, 3, 0, 0, 0, 1]))[0] == b""                         # another device's address
    assert ask(b, line, dev, bytes([0x11, 3, 0, 0, 0, 1]), crc=b"\x00\x00")[0] == b""        # a wrong CRC
    reply, _ = ask(b, line, dev, bytes([0x11, 3, 0, 0, 0, 1]))                               # and it still listens
    assert reply[:3] == bytes([0x11, 3, 2])


def test_the_device_refuses_what_it_cannot_do():
    b, line, dev = device()
    for request, code in ((bytes([0x11, 4, 0, 0, 0, 1]), 1),           # a function it does not have
                          (bytes([0x11, 3, 0, 15, 0, 2]), 2),          # past the end of the table
                          (bytes([0x11, 6, 0, 16, 0, 1]), 2),
                          (bytes([0x11, 3, 0, 0]), 3)):                # too short
        reply, _ = ask(b, line, dev, request)
        body = bytes([0x11, request[1] | 0x80, code])
        assert reply == body + crc16(body)


@needs_sigrok
def test_the_device_s_answer_read_by_sigrok():
    b, line, dev = device()
    dev.registers[0:2] = [0x00AB, 0x00CD]
    _, wave = ask(b, line, dev, bytes([0x11, 3, 0, 0, 0, 2]))
    out = decode(wave + [1] * 3000, 1_000_000, "uart:rx=0:baudrate=31250,modbus", "modbus", channels=1, idle=1, lead=200)   # (on RX: the answering side)
    text = " / ".join(out)
    assert "CRC correct" in text and "Slave ID: 17" in text, text
