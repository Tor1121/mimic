"""Move one bad half-clock sample across both payload bytes of a FlexRay frame."""
import pytest

from flexray_vote import FRAMES, LINES, receive


@pytest.mark.parametrize("mhz", [40, 48])
@pytest.mark.parametrize("phase", [0, 5])
@pytest.mark.parametrize("bit", range(16))
def test_single_glitch(mhz, phase, bit):
    # 64 idle bits, five TSS bits, FSS, five header bytes with BSS.
    # Each payload byte has its own two-bit BSS too.
    index = 64 + 5 + 1 + 5 * 10 + 10 * (bit // 8) + 2 + bit % 8
    assert LINES[0][index] == (FRAMES[0][5 + bit // 8] >> (7 - bit % 8)) & 1
    offsets = [j for j in range(2 * ((len(LINES[0]) * mhz - phase) // 10))
               if (5 * j + phase) // mhz == index]
    assert len(offsets) in (8, 9, 10)
    wanted = [(FRAMES[0], True, True)]
    bad = []
    for flip in offsets:
        result = receive(0, mhz, False, False, phase, flip)
        if result != wanted:
            # A strobe error should change this bit and fail both CRC checks.
            damaged = FRAMES[0].copy()
            damaged[5 + bit // 8] ^= 1 << (7 - bit % 8)
            assert result == [(damaged, False, False)]
            bad.append(flip)
    assert len(bad) == 1 and bad[0] % 2 == 1
    print("strobe", mhz, phase, bit, bad[0], len(offsets))
