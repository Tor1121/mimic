"""Exhaust every capture length, including the first address that will not fit."""
import random

import pytest

from addresses import Recorder, Trace, unpack
from mimic import regs
from util import Bench


def sample(sm, spi, joined):
    bus = 128
    b = Bench(spi=spi, pads=lambda: bus)
    log = Recorder(b.host, sm, joined)
    limit = 144 if joined else 80
    assert log.capacity == limit

    def through(values, low=2, high=6):
        nonlocal bus
        log.arm()
        if not joined:
            for i in range(4):
                b.host.put(sm, 17 * i)
        for address in values:
            bus = address << 2
            b.run(low)
            bus = 128
            b.run(high)
        result = log.stop()
        assert result == Trace(values[:limit], len(values) > limit)
        assert b.host.rx_empty(sm)
        assert b.host.tx_level(sm) == (0 if joined else 4)
        assert not b.bus.read(regs.FDEBUG) & (0x11111111 << sm)

    return through


@pytest.mark.parametrize("joined", [False, True])
def test_every_length(joined):
    rng = random.Random(8314)
    transfer = sample(3, False, joined)
    for n in range((144 if joined else 80) + 2):
        transfer(tuple(rng.randrange(4) for _ in range(n)))


@pytest.mark.parametrize("joined", [False, True])
@pytest.mark.parametrize("sm", range(4))
def test_host_spi(sm, joined):
    transfer = sample(sm, True, joined)
    for n in (147, 79, 80, 144):
        transfer(tuple((i * 3 + i // 7) % 4 for i in range(n)), 12, 12)


def test_long_pauses_and_short_last_interval():
    bus = 128
    b = Bench(pads=lambda: bus)
    log = Recorder(b.host)
    log.arm()
    values = tuple((k % 4) ^ (k // 13 % 4) for k in range(144))
    rng = random.Random(7184)
    for n, value in enumerate(values):
        bus = value << 2
        b.run(rng.randrange(2, 80))
        bus = 128
        if n + 1 < len(values):
            b.run(rng.randrange(6, 80))
    assert log.stop() == Trace(values, False)


def test_busy():
    bus = 128
    b = Bench(pads=lambda: bus)
    with pytest.raises(ValueError):
        Recorder(b.host, -1)
    log = Recorder(b.host)
    with pytest.raises(RuntimeError):
        log.stop()
    log.arm()
    with pytest.raises(RuntimeError):
        log.arm()
    bus = 0
    b.run(4)
    with pytest.raises(RuntimeError, match="active"):
        log.stop()
    for size in (1, -2, 34):
        with pytest.raises(ValueError):
            unpack(0, size)
