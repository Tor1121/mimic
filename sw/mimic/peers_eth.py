"""The far end of a 10BASE-T cable, for tests: what a sender puts on the
line, as the level at each moment the chip looks at it.

The chip's Manchester receiver looks twice a clock (on both edges), so a
bench asks `sample()` twice per clock, for the falling edge first:

    cable = Cable()
    sim = Sim(pads=lambda: cable.sample() << RD, mid=lambda: cable.sample() << RD)
    cable.send(frame)
"""
import random
import zlib


def wire_bits(frame, crc=None, preamble=7):
    """A frame as bits on the wire: preamble, start of frame, the frame, its
    CRC-32 (or the four bytes given), each byte low bit first."""
    if crc is None:
        crc = zlib.crc32(frame).to_bytes(4, "little")
    bits = []
    for byte in bytes([0x55] * preamble + [0xD5]) + bytes(frame) + bytes(crc):
        bits += [(byte >> k) & 1 for k in range(8)]
    return bits


class Cable:
    """A line that rests low. Time is in nanoseconds."""

    def __init__(self, sample_ns=12.5, seed=1):
        self.rng = random.Random(seed)
        self.ts = sample_ns
        self.t = self.rng.uniform(0, sample_ns)      # the chip's clock and the sender's are strangers
        self.edges = []                              # (time, level after), in order
        self.level, self.i = 0, 0
        self.end = 0.0                               # the line is free from here on

    def _edges(self, levels):
        """levels: [(time, level)]. Keep those that change the line."""
        last = self.edges[-1][1] if self.edges else self.level
        for when, new in levels:
            if new != last:
                self.edges.append((when, new))
                last = new

    def send(self, frame, gap=9600.0, bit_ns=100.0, jitter=0.0, distortion=0.0, crc=None,
             preamble=7, bits=None):
        """Put a frame on the line once it is free and `gap` ns have passed
        (the standard's gap between frames is 9,600 ns). jitter: every edge
        moved at random by up to that much, either way. distortion: rising
        edges late and falling edges early by half of it each, as an input
        with an off-centre threshold sees them. bits: these bits, as they
        are, in place of a frame. Returns the time the frame ends."""
        t = max(self.t, self.end) + gap
        levels = []

        def to(level, when):
            levels.append((when + self.rng.uniform(-jitter, jitter)
                           + (distortion / 2 if level else -distortion / 2), level))
        for b in (wire_bits(frame, crc, preamble) if bits is None else bits):
            to(1 - b, t)                 # a 1 is low, then high
            to(b, t + bit_ns / 2)
            t += bit_ns
        to(1, t)                         # end of frame: high for three bit times,
        to(0, t + 3 * bit_ns)            # then the line rests
        self._edges(levels)
        self.end = t + 3 * bit_ns
        return self.end

    def pulse(self, gap=1000.0, width=100.0):
        """A link pulse: high for one bit time."""
        t = max(self.t, self.end) + gap
        self._edges([(t, 1), (t + width, 0)])
        self.end = t + width

    def sample(self):
        """The level now; the next call is one sample period later."""
        while self.i < len(self.edges) and self.edges[self.i][0] <= self.t:
            self.level = self.edges[self.i][1]
            self.i += 1
        self.t += self.ts
        return self.level

    def busy(self):
        return self.t < self.end
