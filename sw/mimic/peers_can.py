"""A CAN bus for the tests: frames as bits, a line for a transmitter to be
checked against, and a node that listens and acknowledges or sends. Written
from the CAN 2.0 specification (part A, 11-bit identifiers), separately
from the programs it tests.

On the bus a 0 is *dominant* and a 1 is *recessive*: any node that sends a 0
wins over the nodes that send a 1. Levels here are what a transceiver's RXD
pin shows: 0 for dominant."""

POLY = 0x4599                       # CRC-15: x^15 + x^14 + x^10 + x^8 + x^7 + x^4 + x^3 + 1


def crc15(bits):
    reg = 0
    for b in bits:
        top = (reg >> 14) & 1
        reg = (reg << 1) & 0x7FFF
        if top ^ b:
            reg ^= POLY
    return reg


def msb_first(value, n):
    return [(value >> (n - 1 - k)) & 1 for k in range(n)]


def fields(ident, data, rtr=False):
    """Start of frame, identifier, RTR, IDE, r0, the data length code and the
    data: everything the CRC covers, before stuffing."""
    assert 0 <= ident < 0x800 and len(data) <= 8
    bits = [0] + msb_first(ident, 11) + [int(rtr), 0, 0] + msb_first(len(data), 4)
    if not rtr:
        for byte in data:
            bits += msb_first(byte, 8)
    return bits


def stuff(bits):
    """After five equal bits, of either kind, one of the opposite kind,
    which counts as the first of what follows."""
    out, run, last = [], 0, None
    for b in bits:
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        if run == 5:
            last ^= 1
            out.append(last)
            run = 1
    return out


def unstuff(bits):
    """Undo stuff(); None if six equal bits turn up."""
    out, run, last, skip = [], 0, None, False
    for b in bits:
        if skip:
            if b == last:
                return None
            skip, run, last = False, 1, b
            continue
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        skip = run == 5
    return out


def frame(ident, data, rtr=False):
    """A whole frame as the sender puts it on the bus, a level per bit time:
    the stuffed part, then CRC delimiter, ACK slot (recessive from the
    sender), ACK delimiter and seven bits of end of frame."""
    body = fields(ident, data, rtr)
    return stuff(body + msb_first(crc15(body), 15)) + [1, 1, 1] + [1] * 7


def parse(levels):
    """What a listener makes of the levels of one frame, from its start bit:
    (identifier, data, RTR, where the ACK slot is), or a string saying what
    is wrong with it. `levels` may run on after the frame."""
    got, run, last, skip, i = [], 0, None, False, 0
    need = 19
    while len(got) < need:
        if i >= len(levels):
            return "the frame is cut short"
        b = levels[i]
        i += 1
        if skip:
            if b == last:
                return "six equal bits at bit %d" % i
            skip, run, last = False, 1, b
            continue
        got.append(b)
        run = run + 1 if b == last else 1
        last = b
        skip = run == 5
        if len(got) == 19:
            n = int("".join(map(str, got[15:19])), 2)
            if n > 8:
                return "a data length of %d" % n
            need = 19 + (0 if got[12] else 8 * n) + 15
    if skip:                                     # a stuff bit after the last bit of the CRC
        if i >= len(levels):
            return "the frame is cut short"
        if levels[i] == last:
            return "six equal bits at the end of the CRC"
        i += 1
    if got[0] != 0 or got[13] or got[14]:
        return "not a frame with an 11-bit identifier"
    if crc15(got) != 0:
        return "the CRC is wrong"
    if i >= len(levels):
        return "the frame is cut short"
    if levels[i] != 1:
        return "no CRC delimiter"
    ident = int("".join(map(str, got[1:12])), 2)
    data = bytes(int("".join(map(str, got[19 + 8 * k:27 + 8 * k])), 2) for k in range((len(got) - 34) // 8))
    return ident, data, bool(got[12]), i + 1


class Node:
    """Another node on the bus, at `clocks` chip clocks a bit. clock(level)
    is called once a chip clock with the bus level and returns what this
    node drives (0 dominant, 1 recessive). It acknowledges every good frame
    it hears (unless `ack` is False) and keeps it in `heard`; frames queued
    with send() go out when the bus has been idle for eleven bit times, and
    `acked` then says for each whether somebody acknowledged it."""

    def __init__(self, clocks=16, ack=True):
        self.n, self.ack = clocks, ack
        self.heard, self.errors, self.acked = [], [], []
        self._queue, self._out = [], []           # frames to send; levels still to drive, one per clock
        self._was, self._idle = 1, 0              # the bus a clock ago; clocks it has been recessive
        self._rx = None                           # receiving: [clocks into the frame, levels sampled so far]
        self._ack_at = None                       # sending: the clock at which to look for the ACK
        self._t = 0

    def send(self, ident, data, rtr=False):
        self._queue.append(frame(ident, data, rtr))

    def clock(self, level):
        self._t += 1
        drive = 1
        if self._out:                             # sending
            drive = self._out.pop(0)
            if self._ack_at is not None and self._t == self._ack_at:
                self.acked.append(level == 0)
                self._ack_at = None
        elif self._rx is not None:                # receiving: a sample in the middle of each bit
            t, levels = self._rx
            if t % self.n == self.n // 2:
                levels.append(level)
                p = parse(levels)
                if isinstance(p, tuple):          # complete and good: the next bit time is the ACK slot
                    ident, data, rtr, _ = p
                    self.heard.append((ident, data, rtr))
                    if self.ack:
                        self._out = [1] * (self.n - self.n // 2 - 1) + [0] * self.n
                    self._rx = None
                elif p != "the frame is cut short":
                    self.errors.append(p)
                    self._rx = None
            if self._rx is not None:
                self._rx[0] = t + 1
        elif self._was == 1 and level == 0 and self._idle >= 3 * self.n:
            self._rx = [1, []]                    # a start bit: this clock is its first
        elif self._queue and self._idle >= 11 * self.n:
            f = self._queue.pop(0)
            self._out = [b for b in f for _ in range(self.n)]
            self._ack_at = self._t + (len(f) - 9) * self.n + self.n // 2 + 1
            drive = self._out.pop(0)
        self._idle = self._idle + 1 if level else 0
        self._was = level
        return drive
