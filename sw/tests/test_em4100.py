"""EM4100 Read Only Contactless Identification Device datasheet (2004),
pp. 1, 4–5. Manchester memory array and modulator control in figure 6."""
import pytest

import sigrok
from mimic.drivers.em4100 import Em4100
from util import Bench, example

PIN = 6


def capture(tag, field, cycles):
    # Four samples per field period. Find the first switch-on after setup.
    rate = field * 4
    b = Bench()
    tx = Em4100(b.host, 1, example("em4100"), PIN, rate, field, cycles)
    tx.start(tag)
    start = len(b.out)
    b.run(4 * cycles * (2 * 64 + 2))
    wave = b.line(PIN)
    first = wave.index(0, start)
    tx.stop()
    b.run(100)
    assert all(oe & (1 << PIN) for oe in b.oe[start:])
    assert b.line(PIN)[-100:] == [1] * 100
    return wave[first:]


def read_frame(wave, half):
    """Every half lasts exactly 16 or 32 carrier periods. Read the
    second level, checking the opposite level throughout the first half."""
    bits = []
    for i in range(0, 128 * half, 2 * half):
        bit = wave[i + half]
        assert wave[i:i + 2 * half] == [1 - bit] * half + [bit] * half
        bits.append(bit)
    assert bits[:9] == [1] * 9 and bits[-1] == 0
    rows = [bits[i:i + 5] for i in range(9, 59, 5)]
    assert all(sum(row) % 2 == 0 for row in rows)
    for col in range(4):
        assert (sum(row[col] for row in rows) + bits[59 + col]) % 2 == 0
    return int("".join(str(bit) for row in rows for bit in row[:4]), 2)


@pytest.mark.parametrize("field,cycles,tag", [(100000, 32, 0), (150000, 64, 0xFFFFFFFFFF),
                                             (125000, 64, 0x1203456789), (125000, 32, 0x00DEADBEEF)])
def test_manchester_and_repetition(field, cycles, tag):
    wave = capture(tag, field, cycles)
    half = 4 * cycles // 2
    for offset in (0, 128 * half):
        assert read_frame(wave[offset:], half) == tag


@pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
@pytest.mark.parametrize("cycles,tag", [(64, 0x1203456789), (32, 0x00DEADBEEF)])
def test_em4100_sigrok(cycles, tag):
    wave = capture(tag, 125000, cycles)
    # Active low is the switch polarity. Start at the first mid-bit edge
    # so the decoder measures a full half-period before its first edge.
    out = sigrok.decode(wave[2 * cycles:], 500000,
                        "em4100:data=0:polarity=active-low:datarate=%d" % cycles,
                        "em4100=tags", channels=1)
    assert out == ["Tag: %010X" % tag] * 2
