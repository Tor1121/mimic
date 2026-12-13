"""Aosong DHT11 V1.3, section 7, examples and table 4 (times in us).
https://github.com/libdriver/dht11/blob/4e68f7c7d31e871413ed4aa4c2f42748193a061f/datasheet/dht11_datasheet.pdf
"""
import pytest

from mimic.drivers.dht11 import Dht11
from mimic.sim import Sim
from util import example

DATA = 3
# Tgo, Trel, Treh, TLOW, TH0, TH1, Ten. Include the closest pair of highs.
FAST = (10, 81, 85, 52, 23, 68, 52)
SLOW = (20, 85, 88, 56, 27, 74, 56)
CLOSE = (13, 83, 87, 54, 27, 68, 54)


def reply(frame, timing):
    go, ack_low, ack_high, low, zero, one, end = timing
    yield from [1] * go
    yield from [0] * ack_low
    yield from [1] * ack_high
    for byte in frame:
        for shift in range(7, -1, -1):
            yield from [0] * low
            yield from [1] * (one if byte & (1 << shift) else zero)
    yield from [0] * end


class Sensor:
    """One sample per us. Only start the reply when the host releases DATA."""
    def __init__(self, frame, timing=CLOSE):
        self.sim = Sim(pads=self.pads)
        self.start = None
        self.responding = False
        self.wave = reply(frame, timing) if frame is not None else iter(())

    def pads(self):
        chip = self.sim.model
        now = len(self.sim.out)
        if chip.pads_oe & (1 << DATA):
            assert not self.responding, "host drove over the reply"
            assert not chip.pads_out & (1 << DATA), "must never drive high"
            if self.start is None:
                self.start = now
            assert now - self.start < 30_000
            return 0
        if self.start is None:
            return 1 << DATA
        if not self.responding:
            assert 18_000 <= now - self.start <= 30_000
            self.responding = True
        return next(self.wave, 1) << DATA


@pytest.mark.parametrize("timing", [FAST, SLOW, CLOSE])
def test_published_measurement_at_timing_limits(timing):
    sensor = Sensor(bytes.fromhex("35 00 18 04 51"), timing)
    dev = Dht11(sensor.sim.host, 2, example("dht11"), DATA, 1e6)
    assert dev.read() == (53, 24.4)
    assert sensor.responding and next(sensor.wave, None) is None
    assert not sensor.sim.model.pads_oe & (1 << DATA)


def test_negative_temperature():
    sensor = Sensor(bytes.fromhex("5f 00 13 89 fb"))  # 95 + 19 + 137 = 251
    dev = Dht11(sensor.sim.host, 0, example("dht11"), DATA, 1e6)
    assert dev.read() == (95, -19.9)


def test_published_bad_checksum():
    sensor = Sensor(bytes.fromhex("35 00 18 04 49"))
    dev = Dht11(sensor.sim.host, 0, example("dht11"), DATA, 1e6)
    with pytest.raises(ValueError, match="checksum"):
        dev.read()


@pytest.mark.parametrize("frame", [None, b"\x35\x00\x18"])
def test_missing_sensor_or_reply_cut_short_then_a_good_read(frame):
    sensor = Sensor(frame)
    dev = Dht11(sensor.sim.host, 1, example("dht11"), DATA, 1e6)
    with pytest.raises(TimeoutError, match="incomplete"):
        dev.read()
    assert sensor.responding
    # Substitute a fresh sensor without resetting the machine or its FIFO.
    sensor.start = None
    sensor.responding = False
    sensor.wave = reply(bytes.fromhex("35 00 0a 81 c0"), FAST)
    assert dev.read() == (53, -10.1)


def test_release_must_be_seen_before_response():
    # The pulled-up wire may still read low just after the host stops
    # driving. Tgo starts at the rising edge. Only the *next* low is Trel.
    from itertools import chain

    sensor = Sensor(bytes.fromhex("35 00 18 04 51"), FAST)
    sensor.wave = chain([0, 0], sensor.wave)  # 2 us to cross the input threshold
    dev = Dht11(sensor.sim.host, 0, example("dht11"), DATA, 1e6)
    assert dev.read() == (53, 24.4)
    assert next(sensor.wave, None) is None
