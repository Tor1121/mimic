"""Send a stream of independent 10BASE-T frames without host traffic between frames."""
import os
import random
from zlib import crc32

import pytest

from burst import Burst, Frame, decode
from mimic.peers_eth import Cable, wire_bits
from mimic.sim import Sim


RATE = int(os.environ.get("BURST_MHZ", "40"))


def bench(spi=False):
    cable = Cable(sample_ns=500 / RATE)

    def sample():
        return cable.sample() << 6

    sim = Sim(spi=spi, pads=sample, mid=sample)
    return sim, cable, Burst(sim.host, 6, mhz=RATE)


def raw(body):
    return body + crc32(body).to_bytes(4, "little")


def run(sim, cable):
    clocks = round((cable.end - cable.t) * RATE / 1000) + 60
    sim.run(clocks)


def test_thirty_in_a_row():
    sim, cable, port = bench()
    frames = [random.Random(n).randbytes(60) for n in range(31)]
    # Deliberately cross the end of SRAM. Four words must remain untouched.
    start = 900
    guard = [0xA48D, 0xFEB2, 0x81E9, 0x2721]
    sim.host.store_write(start - 4, guard)
    port.arm(30, start=start)
    assert port.read() is None
    bit = 100 / 1.0001
    for body in frames:
        # Cable.end already includes the three-bit high pulse. From the
        # last FCS bit to the next preamble we leave 96 bit times.
        cable.send(body, bit_ns=bit, gap=93 * bit)
    run(sim, cable)
    assert sim.host.stream_left(rx=True) == (0, False)
    assert port.read() == [Frame(raw(body), True, False) for body in frames[:30]]
    assert sim.host.store_read(start - 4, 4) == guard
    assert port.read() is None


@pytest.mark.parametrize("spi", [False, True])
def test_mixed_sizes_and_bad_frames(spi):
    sim, cable, port = bench(spi)
    port.arm(7, 70)
    a, b, c = (bytes(range(n)) for n in (60, 61, 66))
    long = bytes(range(127))
    bad = b"\0" * 4
    cut = wire_bits(b)[:-2]
    expected = [Frame(raw(a), True, False), Frame(b + bad, False, False),
                Frame(raw(long)[:70], False, True), Frame(raw(b)[:-1], False, False),
                Frame(raw(b), True, False), Frame(raw(a[:-1]), False, False),
                Frame(raw(c), True, False)]
    for body, options in ((a, {}), (b, {"crc": bad}), (long, {}), (b, {"bits": cut}),
                          (b, {}), (a[:-1], {}), (c, {})):
        cable.send(body, bit_ns=100 / 0.9999, jitter=3.5, **options)
    run(sim, cable)
    assert port.read() == expected
    port.arm(2, 70)
    cable.send(b)
    run(sim, cable)
    assert port.read() is None
    cable.send(c)
    run(sim, cable)
    assert port.read() == [Frame(raw(b), True, False), Frame(raw(c), True, False)]


def test_maximum_single_and_two_half_frames():
    sim, cable, port = bench()
    for n, count in ((1514, 1), (1014, 2)):
        frames = [random.Random(n + i).randbytes(n) for i in range(count)]
        port.arm(count, n + 4)
        for body in frames:
            cable.send(body, gap=9300, jitter=3.5)
        run(sim, cable)
        assert port.read() == [Frame(raw(body), True, False) for body in frames]


def test_cancel_during_data():
    sim, cable, port = bench()
    port.arm(2, 128)
    cable.send(bytes(110))
    sim.run(2000)
    with pytest.raises(RuntimeError):
        port.arm(1)
    port.cancel()
    assert not sim.host.stream_left(rx=True)[1]
    port.arm(1)
    body = bytes(range(60))
    cable.send(body)
    run(sim, cable)
    assert port.read() == [Frame(raw(body), True, False)]


def test_reject_bad_sizes_and_damaged_trailers():
    sim, _, port = bench()
    for args in [(0,), (31,), (2, 1020), (2, 63), (1, 1519), (1, 65),
                 (1, 64, -1), (1, 64, 1024), (2.0,)]:
        with pytest.raises(ValueError):
            port.arm(*args)
    with pytest.raises(ValueError):
        Burst(sim.host, 6, mhz=41)
    for words in [[], [0, 0], [0, 513 << 2], [0, 0, 512 << 2]]:
        with pytest.raises(ValueError):
            decode(words, 1, 64)
    assert not sim.host.stream_left(rx=True)[1]
