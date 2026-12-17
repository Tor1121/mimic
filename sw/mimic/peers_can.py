"""A CAN bus for the tests: frames as bits, a line for a transmitter to be
checked against, and a node that listens and acknowledges or sends. Written
from the CAN 2.0 specification (11 or 29 identifier bits), separately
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


def frame_bad_crc(ident, data):
    """A frame as frame() makes it, but with the last bit of the CRC wrong."""
    body = fields(ident, data)
    crc = msb_first(crc15(body) ^ 1, 15)
    return stuff(body + crc) + [1, 1, 1] + [1] * 7


def frame29(ident, data, rtr=False):
    """A frame with a 29-bit identifier (CAN 2.0 part B)."""
    assert 0 <= ident < (1 << 29) and len(data) <= 8
    body = [0] + msb_first(ident >> 18, 11) + [1, 1] + msb_first(ident & 0x3FFFF, 18) + [int(rtr), 0, 0]
    body += msb_first(len(data), 4)
    if not rtr:
        for byte in data:
            body += msb_first(byte, 8)
    return stuff(body + msb_first(crc15(body), 15)) + [1, 1, 1] + [1] * 7


def parse(levels, mixed=False):
    """What a listener makes of the levels of one frame, from its start bit:
    (identifier, data, RTR, where the ACK slot is), or a string saying what
    is wrong with it. `levels` may run on after the frame."""
    got, run, last, skip, i = [], 0, None, False, 0
    need = header = 19
    extended = False
    rtr = 12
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
        if mixed and len(got) == 14 and got[13]:
            extended = True
            need = header = 39
            rtr = 32
        if len(got) == header:
            n = int("".join(map(str, got[header - 4:header])), 2)
            if n > 8:
                return "a data length of %d" % n
            need = header + (0 if got[rtr] else 8 * n) + 15
    if skip:                                     # a stuff bit after the last bit of the CRC
        if i >= len(levels):
            return "the frame is cut short"
        if levels[i] == last:
            return "six equal bits at the end of the CRC"
        i += 1
    if extended and (got[0] or not got[12] or got[33] or got[34]):
        return "not an extended frame"
    if not extended and (got[0] != 0 or got[13] or got[14]):
        return "not a frame with an 11-bit identifier"
    if crc15(got) != 0:
        return "the CRC is wrong"
    if i >= len(levels):
        return "the frame is cut short"
    if levels[i] != 1:
        return "no CRC delimiter"
    ident = int("".join(map(str, got[1:12])), 2)
    if extended:
        ident = (ident << 18) | int("".join(map(str, got[14:32])), 2)
    data = bytes(int("".join(map(str, got[k:k + 8])), 2) for k in range(header, len(got) - 15, 8))
    return ident, data, bool(got[rtr]), i + 1


class Node:
    """Another node on the bus, at `clocks` chip clocks a bit (not
    necessarily a whole number: its clock is its own), looking at each bit
    `sample` of the way through it (CAN nodes are usually set to 0.75 or
    0.875). clock(level) is called once a chip clock with the bus level and
    returns what this node drives (0 dominant, 1 recessive). While it
    listens it gets in step at the start bit and again at every edge from
    recessive to dominant, by up to a quarter of a bit, as CAN nodes do.

    It acknowledges every good frame it hears (unless `ack` is False) and
    keeps it in `heard`. Frames queued with send() go out when the bus has
    been idle for eleven bit times, or together with another node's frame
    that starts in the last of those bit times; if this node then sends a
    recessive bit and sees a dominant one, it stops sending, listens to the
    rest, and tries again later (`lost` counts these). `acked` says for
    each frame that went out whole whether somebody acknowledged it."""

    def __init__(self, clocks=16, ack=True, sample=0.75, mixed=False):
        self.mixed = mixed
        self.n, self.ack, self.s = clocks, ack, sample
        self.heard, self.errors, self.acked, self.lost = [], [], [], 0
        self._queue = []                          # frames to send
        self._tx = None                           # sending: [first clock, levels, ACK slot looked at, bus as sampled]
        self._rx = None                           # receiving: [first clock, levels sampled so far]
        self._ack = None                          # acknowledging: (from this clock, to this one)
        self._was, self._idle = 1, 0              # the bus a clock ago; clocks it has been recessive
        self._t = 0

    def send(self, ident, data, rtr=False):
        self._queue.append(frame(ident, data, rtr))

    def send_levels(self, levels):
        """Any frame, as a level per bit time, ending as frame() ends."""
        self._queue.append(list(levels))

    def clock(self, level):
        self._t += 1
        drive = 1
        if self._tx is None and self._rx is None and self._ack is None:
            if self._was == 1 and level == 0 and self._idle >= 3 * self.n:
                if self._queue and self._idle >= 10 * self.n:
                    # somebody's start bit in the third bit of the intermission: ours goes with it
                    self._tx = [self._t, self._queue.pop(0), False, []]
                else:
                    self._rx = [self._t, []]      # a start bit: this clock is its first
            elif self._queue and self._idle >= 11 * self.n:
                self._tx = [self._t, self._queue.pop(0), False, []]
        if self._tx is not None:                  # sending
            t0, levels, looked, seen = self._tx
            bit = (self._t - t0) / self.n
            if len(seen) < len(levels) - 10 and bit >= len(seen) + self.s:
                seen.append(level)                # the bus, where this node looks at each bit
                if levels[len(seen) - 1] == 1 and level == 0:
                    self.lost += 1                # somebody else's dominant bit: off the bus, and listen
                    self._queue.insert(0, levels)
                    self._rx, self._tx = [t0, [0] + seen[1:]], None
            if self._tx is not None:
                if not looked and bit >= len(levels) - 9 + self.s:
                    self.acked.append(level == 0) # the ACK slot (the bus as it was a clock ago)
                    self._tx[2] = True
                if bit >= len(levels):
                    self._tx = None
                else:
                    drive = levels[int(bit)]
        elif self._rx is not None:                # receiving: one look at each bit
            if self._was == 1 and level == 0:     # an edge: it should be where a bit begins
                phase = (self._t - self._rx[0]) / self.n
                self._rx[0] += max(-0.25, min(0.25, phase - round(phase))) * self.n
            t0, levels = self._rx
            if (self._t - t0) / self.n >= len(levels) + self.s:
                levels.append(level)
                p = parse(levels, mixed=self.mixed)
                if isinstance(p, tuple):          # complete and good: the next bit time is the ACK slot
                    ident, data, rtr, _ = p
                    self.heard.append((ident, data, rtr))
                    if self.ack:
                        self._ack = (t0 + len(levels) * self.n, t0 + (len(levels) + 1) * self.n)
                    self._rx = None
                elif p != "the frame is cut short":
                    self.errors.append(p)
                    self._rx = None
        if self._ack is not None:
            if self._t >= self._ack[1]:
                self._ack = None
            elif self._t >= self._ack[0]:
                drive = 0
        self._idle = self._idle + 1 if level else 0
        self._was = level
        return drive
