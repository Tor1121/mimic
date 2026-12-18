"""Non-blind second attempt at low-speed data frames on the original PIO."""
import random

import pytest

from sigrok import decode
from verif.heldout.second.lfast.driver import channel_a


def contents():
    rng = random.Random(5134)  # round's opaque payload seed
    for n in (4, 8, 12, 36):
        for _ in range(3):
            yield rng.randbytes(n)


def expected(payload):
    n = len(payload)
    return ["Sync OK", f"{8*n} bit / {n} byte", "Data Channel A", "1",
            *(f"{b:02X}" for b in payload), "LVDS sleep mode request"]


@pytest.mark.parametrize("payload", list(contents()), ids=lambda b: b.hex()[:8])
def test_data(first, payload):
    frame = channel_a(payload)
    wave = first.transmit([frame], spi=True)
    first.check_wire(wave, [frame])
    assert first.fields(wave) == expected(payload)
    bits = decode(wave, first.CLK, "lfast:data=0", "lfast=bit", channels=1)
    assert "".join(bits) == first.bits(*frame)


@pytest.mark.parametrize("old,wrong", [
    ("set pins, 1 [7]", "set pins, 0 [7]"),
    ("out x, 16 [3]", "out null, 16\n    set x, 23 [2]"),
])
def test_wrong_program(first, old, wrong):
    payload = next(contents())
    frames = [channel_a(payload)]
    wave = first.transmit(frames, first.SOURCE.replace(old, wrong, 1))
    assert first.fields(wave) != expected(payload)
    with pytest.raises(AssertionError):
        first.check_wire(wave, frames)


def test_long_run(first):
    # A separate counterexample. Keep the exact pad check even on a miss.
    payload = bytes(range(4))
    frames = [channel_a(payload)]
    wave = first.transmit(frames)
    first.check_wire(wave, frames)
    lines = first.fields(wave)
    assert lines != expected(payload)
    assert "Wrong Sync Value: 8101" in lines
