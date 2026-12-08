"""HDLC on a clocked line. Sending: the chip's coder stuffs and its CRC
unit makes the frame check; a decoder written here from the definition
reads the two wires. Receiving: the program destuffs and finds the flags,
the CRC unit judges; the sender is written here from the definition, and
is also the chip's own."""
import random

import pytest

from mimic.asm import assemble
from mimic.drivers.hdlc import HdlcRx, HdlcTx, residue
from util import EXAMPLES, Bench

PROGS = assemble((EXAMPLES / "hdlc.pio").read_text())
DATA, CLOCK = 2, 3


def fcs(data):
    """CRC-16/X-25 from its definition: reflected 0x1021, start and final XOR all ones."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    crc ^= 0xFFFF
    return bytes([crc & 0xFF, crc >> 8])


def wire_bits(data, check=None):
    """The bits of a frame as they travel: flag, stuffed body, flag."""
    body = [(byte >> k) & 1 for byte in data + (fcs(data) if check is None else check) for k in range(8)]
    out, ones = [], 0
    for bit in body:
        out.append(bit)
        ones = ones + 1 if bit else 0
        if ones == 5:
            out.append(0)
            ones = 0
    flag = [0, 1, 1, 1, 1, 1, 1, 0]
    return flag + out + flag


def frames_in(bits):
    """Frames found in a stream of bits by the definition alone: (data, check right)."""
    out, cur, ones, inside = [], [], 0, False
    for bit in bits:
        if bit:
            ones += 1
            if ones == 6:                                   # a flag: the frame so far, less the flag's own 0 and five ones
                body = cur[:-6]
                if inside and len(body) >= 16 and len(body) % 8 == 0:
                    raw = bytes(sum(body[k + j] << j for j in range(8)) for k in range(0, len(body), 8))
                    out.append((raw[:-2], raw[-2:] == fcs(raw[:-2])))
                cur, inside = [], True
            elif ones < 6:
                cur.append(1)
        else:
            if ones == 5:
                pass                                        # a stuffed 0
            elif ones >= 6:
                pass                                        # the flag's last 0
            else:
                cur.append(0)
            ones = 0
    return out


PAYLOADS = [b"\x01", b"\xff\xff\xff\xff\xff", b"\x7e\x7e\x7d\x7e", bytes(range(16)), b"\x00" * 7,
            b"\xfb\xbe\xef\x1f\xf8", b"Mimic", bytes([0x1F, 0xF8, 0x3E])]


# ---- sending -------------------------------------------------------------------------
def sender():
    b = Bench()
    tx = HdlcTx(b.host, 0, PROGS["hdlc_tx"], DATA, CLOCK, div=2)
    b.run(50)
    return b, tx


def sampled(b, since=0):
    """The data wire at every rise of the clock wire."""
    d, c = b.wave(DATA)[since:], b.wave(CLOCK)[since:]
    return [d[k] for k in range(1, len(c)) if c[k] and not c[k - 1]]


def test_frames_as_the_definition_has_them():
    b, tx = sender()
    for data in PAYLOADS:
        mark = len(b.out)
        tx.send(data)
        while not tx.idle():
            b.run(16)
        b.run(40)
        assert sampled(b, mark) == wire_bits(data), data
    assert frames_in(sampled(b)) == [(d, True) for d in PAYLOADS]


def test_random_frames():
    rng = random.Random(5)
    b, tx = sender()
    sent = []
    for _ in range(30):
        data = bytes(rng.choice([0xFF, 0x7E, 0x1F, 0xF8, rng.randrange(256)]) for _ in range(rng.randrange(1, 24)))
        sent.append(data)
        tx.send(data)
        while not tx.idle():
            b.run(16)
    b.run(40)
    assert frames_in(sampled(b)) == [(d, True) for d in sent]


def test_a_late_host_stretches_the_clock_and_nothing_else():
    b, tx = sender()
    data = bytes(range(40, 60))
    b.host.put(0, (8 * len(data) - 1) << 1)
    for k in range(0, len(data), 4):
        b.run(700)                                           # the host dawdles between words
        b.host.put(0, int.from_bytes(data[k:k + 4], "little"))
    b.run(1500)
    assert frames_in(sampled(b)) == [(data, True)]


# ---- receiving -----------------------------------------------------------------------
class Wires:
    """A sender written from the definition: data changes as the clock falls."""

    def __init__(self, half=12):
        self.half, self.samples, self.at = half, [], 0

    def bits(self, bits):
        for bit in bits:
            self.samples += [(bit, 0)] * self.half + [(bit, 1)] * self.half

    def rest(self, n=4):
        self.samples += [(1, 1)] * (n * 2 * self.half)

    def pads(self):
        d, c = (1, 1)                                  # at rest when everything has been said
        if self.at < len(self.samples):
            d, c = self.samples[self.at]
            self.at += 1
        return (d << DATA) | (c << CLOCK)

    def left(self):
        return len(self.samples) - self.at


def receiver(half=12):
    w = Wires(half)
    b = Bench(pads=w.pads)
    rx = HdlcRx(b.host, 0, PROGS["hdlc_rx"], DATA)
    w.rest(20)
    return b, w, rx


def hear(b, w, rx):
    got = []
    while w.left() > 0:
        b.run(64)
        got += rx.poll()
    b.run(200)
    return got + rx.poll()


def test_the_residue_is_what_the_definition_gives():
    """A good frame, its check, the flag's 0 and five ones, through a CRC
    register written out here: the value the driver sets."""
    reg = 0xFFFF
    data = b"anything at all"
    for bit in [(byte >> k) & 1 for byte in data + fcs(data) for k in range(8)] + [0, 1, 1, 1, 1, 1]:
        top = (reg >> 15) ^ bit
        reg = ((reg << 1) & 0xFFFF) ^ (0x1021 if top else 0)
    assert reg == residue()


def test_frames_arrive_with_the_chip_s_verdict():
    b, w, rx = receiver()
    w.bits([0, 1, 1, 1, 1, 1, 1, 0])                          # a flag to begin with
    for data in PAYLOADS:
        w.bits(wire_bits(data))
        w.rest(3)
    assert hear(b, w, rx) == [(d, True) for d in PAYLOADS]


def test_frames_that_share_a_flag_and_flags_that_fill_the_time():
    b, w, rx = receiver()
    flag = [0, 1, 1, 1, 1, 1, 1, 0]
    w.bits(flag * 3)
    for data in PAYLOADS[:4]:
        w.bits(wire_bits(data)[:-8])                          # no closing flag: the next frame's opening one ends it
    w.bits(flag * 5)
    w.bits(wire_bits(PAYLOADS[4]))
    assert hear(b, w, rx) == [(d, True) for d in PAYLOADS[:5]]


def test_flags_and_ones_that_fill_the_time_cost_the_host_nothing():
    """A line may send flags without end between frames, or ones (with the
    clock running). Neither puts a word in the FIFO."""
    b, w, rx = receiver()
    w.bits([0, 1, 1, 1, 1, 1, 1, 0] * 60)
    w.bits([1] * 300)
    w.bits([0, 1, 1, 1, 1, 1, 1, 0] * 3)
    while w.left() > 0:
        b.run(64)
    assert b.host.rx_level(0) == 0
    w.bits(wire_bits(b"then a frame"))
    assert hear(b, w, rx) == [(b"then a frame", True)]


def test_frames_of_ones_are_still_frames():
    """FF FF has the frame check FF FF: thirty-two ones and not a single 0
    that is not stuffing. It is a frame all the same."""
    assert fcs(b"\xff\xff") == b"\xff\xff"
    b, w, rx = receiver()
    frames = [b"\xff" * n for n in (1, 2, 3, 17)]
    for data in frames:
        w.bits(wire_bits(data))
    assert hear(b, w, rx) == [(d, True) for d in frames]


def test_joining_in_the_middle_of_a_frame():
    b, w, rx = receiver()
    w.bits(wire_bits(bytes(range(30)))[100:])                   # the line as found: the rest of somebody's frame
    w.bits(wire_bits(b"whole"))
    got = hear(b, w, rx)
    assert len(got) == 2 and got[0][1] is False and got[1] == (b"whole", True)


def test_a_damaged_frame_is_marked():
    b, w, rx = receiver()
    w.bits([0, 1, 1, 1, 1, 1, 1, 0])
    w.bits(wire_bits(b"\x10\x20\x30", check=b"\x00\x00"))
    hurt = wire_bits(b"\x55\xaa\x55\xaa")
    hurt[20] ^= 1                                             # one bit of the data
    w.bits(hurt)
    w.bits(wire_bits(b"good"))
    got = hear(b, w, rx)
    assert [g[1] for g in got] == [False, False, True] and got[2][0] == b"good"


@pytest.mark.parametrize("half", [10, 12, 40, 333])
def test_any_clock_slower_than_a_twentieth(half):
    b, w, rx = receiver(half)
    w.bits([0, 1, 1, 1, 1, 1, 1, 0])
    for data in PAYLOADS[:3]:
        w.bits(wire_bits(data))
    assert hear(b, w, rx) == [(d, True) for d in PAYLOADS[:3]]


def test_the_chip_s_own_sender_is_heard():
    a, tx = sender()
    mark = len(a.out)
    for data in PAYLOADS:
        tx.send(data)
        while not tx.idle():
            a.run(16)
    a.run(40)
    b, w, rx = receiver()
    w.bits([0, 1, 1, 1, 1, 1, 1, 0])
    # played six times slower: the sender here makes a bit in four clocks,
    # and the receiver needs twenty
    w.samples += [pair for pair in zip(a.wave(DATA)[mark:], a.wave(CLOCK)[mark:]) for _ in range(6)]
    assert hear(b, w, rx) == [(d, True) for d in PAYLOADS]
