"""AM2302/DHT22 digital humidity and temperature sensor datasheet,
pp. 3–4. The controller sends a start pulse on a pulled-up wire."""
import pytest

import sigrok
from mimic.drivers.am2302 import Am2302
from util import Bench, example, runs

PIN = 4
RATE = 1_000_000


def request(b, width_us):
    """The controller drives only the start pulse, then listens."""
    b.pads_in = 0
    b.run(width_us)
    b.pads_in = 1 << PIN
    b.run(5500)                         # even 40 ones take under 5 ms


def sensor(humidity, temperature):
    b = Bench()
    b.pads_in = 1 << PIN
    device = Am2302(b.host, 2, example("am2302"), PIN, RATE)
    device.queue(humidity, temperature)
    b.run(50)
    return b


def check_response(b, start_us, humidity, temperature, offset=0):
    wire = b.line(PIN)[offset:]
    assert not any(oe & (1 << PIN) for oe in b.oe[offset:offset + wire.index(0) + start_us])
    assert all(not (out & oe & (1 << PIN)) for out, oe in zip(b.out, b.oe))
    assert not b.oe[-1] & (1 << PIN) and wire[-1] == 1
    start, gap, low, high, *bits, end = runs(wire)
    assert start == (0, start_us) and 1000 <= start_us <= 10000
    assert gap[0] == 1 and 20 <= gap[1] <= 40
    assert (low, high) == ((0, 80), (1, 80))
    assert len(bits) == 80 and end == (0, 50)
    word = 0
    for low, high in zip(bits[::2], bits[1::2]):
        assert low == (0, 50) and high[0] == 1
        assert 26 <= high[1] <= 28 or high[1] == 70
        word = (word << 1) | (high[1] == 70)
    frame = word.to_bytes(5, "big")
    assert frame[4] == sum(frame[:4]) % 256
    assert int.from_bytes(frame[:2], "big") == humidity
    raw = int.from_bytes(frame[2:4], "big")
    assert (raw & 0x7FFF) * (-1 if raw & 0x8000 else 1) == temperature
    return frame


@pytest.mark.parametrize("width,rh,temp", [(1000, 652, 351), (1001, 0, 0),
                                            (2000, 1000, -400), (10000, 999, 800)])
def test_sensor_reply(width, rh, temp):
    b = sensor(rh, temp)
    request(b, width)
    frame = check_response(b, width, rh, temp)
    if (rh, temp) == (652, 351):
        assert frame == bytes.fromhex("02 8c 01 5f ee")    # datasheet example


@pytest.mark.parametrize("width", [50, 999])
def test_short_start_keeps_the_measurement(width):
    b = sensor(652, -101)
    request(b, width)
    assert not any(oe & (1 << PIN) for oe in b.oe)
    offset = len(b.out) - 1
    request(b, 1000)
    check_response(b, 1000, 652, -101, offset)


@pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
@pytest.mark.parametrize("rh,temp", [(652, 351), (1000, -101)])
def test_am2302_sigrok(rh, temp):
    b = sensor(rh, temp)
    request(b, 1200)
    frame = check_response(b, 1200, rh, temp)
    out = sigrok.decode(b.line(PIN), RATE, "am230x:sda=0", "am230x=results:bytes", channels=1)
    assert [x for x in out if x.startswith("Byte")] == ["Byte: 0x%02x" % v for v in frame]
    assert [x for x in out if not x.startswith("Byte")] == [
        "Humidity: %.1f %%" % (rh / 10), "Temperature: %.1f °C" % (temp / 10), "Checksum: OK"]


def test_start_requires_a_falling_edge_after_idle():
    # Arming on an already-low wire is not a high-to-low start signal.
    b = Bench()
    b.pads_in = 0
    device = Am2302(b.host, 2, example("am2302"), PIN, RATE)
    device.queue(652, 351)
    request(b, 1500)
    assert not any(oe & (1 << PIN) for oe in b.oe)
    offset = len(b.out) - 1
    request(b, 1000)
    check_response(b, 1000, 652, 351, offset)
