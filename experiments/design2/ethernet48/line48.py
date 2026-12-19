"""Read differential samples on the grid of an independent 10 Mbit/s peer."""
import zlib


def sample_frame(samples):
    """Check a whole burst including the edge positions, end pulse and CRC.

    Each entry is the value of the two enabled pads for one clock.
    The program sets direction a clock before the first preamble bit.
    """
    assert samples[0] == samples[-1] == 0
    levels = samples[1:]
    end = levels.index(0)
    assert not any(levels[end:])
    # Measure the duration up to the end of the three-bit positive pulse.
    bits = round(end * 5 / 24) - 3
    assert bits >= 72 * 8 and bits % 8 == 0
    raw = bytearray(bits // 8)
    for i in range(bits):
        # Read the first and third quarter points of each nominal bit.
        first, second = (levels[(24*i + quarter) // 5] for quarter in (6, 18))
        assert first in (1, 2) and second == (first ^ 3), i
        raw[i // 8] |= (second & 1) << (i % 8)

    # The time of each half bit rounds to the nearest pad clock. Check
    # every sample against that bound, including unchanging boundaries.
    edges = [round(i * 12 / 5) for i in range(bits * 2 + 7)]
    assert edges[-1] == end
    for i, (start, stop) in enumerate(zip(edges, edges[1:])):
        if i >= bits * 2:
            level = 1
        else:
            data = (raw[i // 16] >> (i // 2 % 8)) & 1
            level = 1 if data == i % 2 else 2
        assert all(v == level for v in levels[start:stop]), i
    assert raw[:8] == b"\x55" * 7 + b"\xd5"
    assert zlib.crc32(raw[8:]) == 0x2144DF1C
    return bytes(raw[8:-4])
