"""Independent digital 10BASE-T sender for model and pin tests.

IEEE 802.3 MAC framing and Clause 14 line signalling. Times in ns at
the receive pad, after slicing. Keep the sender clock independent of
the 40 MHz chip, moving transitions before the chip samples them.
"""
import random
import zlib


def frame(body):
    return body + zlib.crc32(body).to_bytes(4, "little")


def edges(raw, *, start=0, ppm=0, jitter=0, seed=1, cut=None):
    """Yield (time, new level) transitions. raw includes the FCS so that
    tests can damage it. cut counts bits after the start delimiter."""
    rng = random.Random(seed)
    bit = 100 / (1 + ppm * 1e-6)    # 10 Mbit/s, up to 100 ppm frequency error
    data = b"\x55" * 7 + b"\xd5" + raw
    count = len(data) * 8 if cut is None else 64 + cut
    level = 0
    for i in range(count):
        value = (data[i // 8] >> (i % 8)) & 1
        # Manchester: one rises at mid-bit, zero falls. Only equal
        # consecutive bits need another transition at the boundary.
        for offset, new in ((0, value ^ 1), (0.5, value)):
            if level != new:
                level = new
                yield start + (i + offset) * bit + rng.uniform(-jitter, jitter), level
    # Positive end-of-transmission pulse, then idle. It occupies the
    # first part of the MAC's 96 bit interpacket gap.
    end = start + count * bit
    if not level:
        yield end, 1
    yield end + 3 * bit, 0
