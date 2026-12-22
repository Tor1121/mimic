"""A common digital wire and independent expected bytes for both receivers."""
import math
import random
import struct
import zlib


def frame(size):
    head = bytes.fromhex("02004d696d63 0274aa00c20e 0800")
    body = head + random.Random(0x8E100 + size).randbytes(size - len(head) - 4)
    return body + zlib.crc32(body).to_bytes(4, "little")


def bad_frame(raw):
    # Alternate a bit in the data with a bit in the transmitted FCS.
    size = len(raw)
    index = 14 + (17 * size) % (size - 18) if size % 2 else size - 4 + (size // 2) % 4
    bad = bytearray(raw)
    bad[index] ^= 1 << ((size // 8) % 8)
    return bytes(bad)


def verified(raw):
    return zlib.crc32(raw[:-4]) == int.from_bytes(raw[-4:], "little")


def expected(raw, cut=None):
    bits = len(raw) * 8 if cut is None else cut
    delivered = raw[:min(bits // 8, 1518)]
    return delivered, not bits % 8 and 64*8 <= bits <= 1518*8 and verified(delivered)


def encode(raw, good):
    return struct.pack("<H?", len(raw), good) + raw


def select(sim, wire, mode):
    from mimic import regs as R

    if mode == "main40":
        assert not hasattr(R, "MRX_CLOCK")
        code = 0
    else:
        code = {"off40": 0, "fixed48": 1, "follow48": 2}[mode]
        sim.host.manchester_rx_clock(48 if code else 40, follow=code == 2)
        assert sim.bus.read(R.MRX_CLOCK) == code
    wire.mhz = 48 if code else 40


class Wire:
    """Use the same sender edge times measured from launch, in ns, on both chips."""

    def __init__(self, pin):
        self.pin = pin
        self.mhz = 40
        self.event = None
        self.level = 0

    def send(self, packet, *, cut=None):
        from eth_10base_t import edges

        assert self.event is None and self.level == 0
        size = len(packet)
        ppm = (-100, 0, 100)[size % 3]
        start = 503.7 + (size % 32) * .75
        # Set time zero at the same point on the wire for both chips.
        self.at = 0
        self.half = 500 / self.mhz
        bits = len(packet) * 8 if cut is None else cut
        self.stream = iter(edges(packet, start=start, ppm=ppm, jitter=3.5, seed=size, cut=cut))
        self.event = next(self.stream)
        duration = start + (64 + bits + 3) * 100 / (1 + ppm * 1e-6)
        return math.ceil(duration / (2 * self.half)) + 96

    def sample(self):
        if self.event is not None:
            while self.event is not None and self.event[0] <= self.at * self.half:
                _, self.level = self.event
                self.event = next(self.stream, None)
            self.at += 1
        return self.level << self.pin
