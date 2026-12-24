"""Receive with edge jitter that can fool the fixed 48 MHz window."""
import math

import pytest

from eth_10base_t import edges
from mimic import regs as R
from mimic.drivers.ethernet import StoreEthernet
from mimic.model import MRX_IDLE, mrx_sample
from test_ethernet_rx import RD, TD, TX
from test_ethernet_store_rx import RX, packet
from util import Bench

HALF = 500 / 48


class Wire:
    def __init__(self):
        self.now = self.level = 0
        self.event = None

    def sample(self):
        while self.event and self.event[0] <= self.now:
            _, self.level = self.event
            self.event = next(self.events, None)
        self.now += HALF
        return self.level << RD

    def send(self, raw, phase, ppm, jitter, seed):
        start = self.now + 503.7 - phase
        self.events = iter(edges(raw, start=start, jitter=jitter, ppm=ppm, seed=seed))
        self.event = next(self.events)
        duration = (64 + 8 * len(raw) + 3) * 100 / (1 + ppm / 1e6) + start - self.now
        return math.ceil(duration / (2 * HALF)) + 200


def test_enable_tracking_and_disable_again():
    b = Bench(spi=True)
    with pytest.raises(ValueError):
        b.host.manchester_rx_clock(40, follow=True)
    b.host.manchester_rx_clock(48, follow=True)
    assert b.bus.read(R.MRX_CLOCK) == 2
    b.host.coder_config(manchester=True, pair=RD)
    with pytest.raises(RuntimeError):
        b.host.manchester_rx_clock(48)
    assert b.bus.read(R.MRX_CLOCK) == 2
    b.host.clear()
    assert b.bus.read(R.MRX_CLOCK) == 0


@pytest.mark.parametrize("size,ppm", [(1517, -100), (1518, 100)])
def test_follow_a_long_frame_with_jitter(size, ppm):
    line = Wire()
    b = Bench(pads=line.sample, mid=line.sample)
    b.host.manchester_rx_clock(48, follow=True)
    rx = StoreEthernet(b.host, TX, RX, TD, RD, pulse_log2=None)
    rx.listen()
    raw = packet(size)
    b.run(line.send(raw, phase=0, ppm=ppm, jitter=12.5, seed=size))
    assert b.host.rx_empty(0)
    assert rx.poll_raw() == (raw, True)


def decode(raw, mode, k, jitter):
    line = Wire()
    count = line.send(raw, HALF * k / 100, 100 * (-1)**k, jitter, k)
    st = (0, MRX_IDLE, 0, 0, 0, 0)
    events = []
    for _ in range(2 * count):
        st, what, _ = mrx_sample(st, line.sample() >> RD, mode)
        if what is not None:
            events.append(what)
    return events


def test_compare_windows_on_identical_independent_edges():
    raw = packet(128)
    expected = ["start", *(("bit", byte >> j & 1) for byte in raw for j in range(8)), "end"]
    for jitter in (3.5, 6, 8, 12.5):
        successes = [sum(decode(raw, mode, k, jitter) == expected for k in range(100))
                     for mode in (1, 2)]
        assert successes[1] == 100
        if jitter <= 6:
            assert successes[0] == 100
        if jitter >= 8:
            assert successes[0] < successes[1]
