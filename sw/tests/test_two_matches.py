"""Two address decoders can watch the same bus or two buses simultaneously."""
from itertools import product

import pytest

from mimic import regs as R
from util import Bench, example, start


def decoder(b, index, base, address):
    lines = {base + bit: address >> bit & 1 for bit in range(4)}
    lines[base + 4] = 0  # active low strobe
    b.host.pin_match(lines, second=bool(index))
    start(b, example("address_match"), sm=index, in_pins=((26, 30)[index],),
          set_pins=(10 + index, 1), enable=False)


@pytest.mark.parametrize("shared", [False, True])
def test_two_strobed_addresses(shared):
    b = Bench()
    decoder(b, 0, 0, 3)
    decoder(b, 1, 0 if shared else 5, 12)
    b.host.enable_in_sync(3)
    for a, other, cs, cs2 in product(range(16), (3, 12), (0, 1), (0, 1)):
        b.pads_in = a | (cs << 4) | (other << 5) | (cs2 << 9)
        b.run(8)
        high = (a == 12 and not cs) if shared else (other == 12 and not cs2)
        assert b.model.pads_out >> 10 & 3 == int(a == 3 and not cs) | (high << 1)


@pytest.mark.parametrize("bypass", [0, 0xFFFF])
def test_both_masks_sample_the_same_clock(bypass):
    b = Bench()
    b.bus.write(R.INPUT_SYNC_BYPASS, bypass)
    b.bus.write(R.PAD_IN_INV, 0x55AA)
    for bit in range(16):
        b.host.pin_match({bit: 1})
        b.host.pin_match({bit: 0}, second=True)
        assert b.bus.read(R.PIN_MATCH_B) == 1 << (16 + bit)
        for pad in (0, 1 << bit, 0):
            b.pads_in = pad ^ 0x55AA
            b.run(4)
        samples = []
        for value in (1, 0, 1, 0, 0, 0, 0):
            b.pads_in = (value << bit) ^ 0x55AA
            vector = b.bus.read(R.PINS)
            samples.append((vector >> 26 & 1, vector >> 30 & 1))
        lag = 1 if bypass else 3
        want = ([0] * lag + [1, 0, 1, 0, 0, 0, 0])[:7]
        assert samples == [(x, 1 - x) for x in want]
    b.host.pin_match(second=True)
    b.run(4)
    assert b.bus.read(R.PIN_MATCH_B) == 0
    assert b.bus.read(R.PIN_MATCH) == 0x80008000
    assert b.bus.read(R.PINS) >> 30 == 0


def test_clear_releases_both_address_decoders():
    b = Bench()
    b.host.pin_match({0: 0})
    b.host.pin_match({1: 0}, second=True)
    b.run(8)
    flags = (1 << R.VPIN_MATCH) | (1 << R.VPIN_MATCH_B)
    assert b.bus.read(R.PINS) & flags == flags
    b.host.clear()
    assert b.bus.read(R.PIN_MATCH_B) == 0
    assert b.bus.read(R.PINS) & flags == 0
