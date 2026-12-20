"""The controller in the standing SPI tests drives an independently armed target."""
import random

import pytest

from burst import Burst
from mimic import regs
from test_spi_target import Controller
from util import Bench


def setup(half=10, spi=False, sm=0):
    bench = Bench(spi=spi, pads=lambda: controller.pads)
    controller = Controller(bench, half)
    return bench, controller, Burst(bench.host, sm)


def held(tx, count):
    return int.from_bytes(tx, "big") >> (len(tx) * 8 - count)


def expect(raw, count):
    size, bits = divmod(count, 8)
    return raw[:size], bits, held(raw, count) & ((1 << bits) - 1)


def test_all_lengths():
    rng = random.Random(821)
    bench, controller, port = setup()
    for count in range(161):
        data, reply = rng.randbytes(20), rng.randbytes(20)
        port.arm(reply)
        assert port.poll() is None
        assert bench.host.tx_level(0) == 4
        assert controller.miso() is None
        controller.select()
        before = len(controller.miso_driven)
        got = controller.bits(held(data, count), n=count)
        assert all(controller.miso_driven[before:])
        controller.select(False)
        assert got == held(reply, count)
        assert controller.miso() is None
        assert port.poll() == expect(data, count)
        assert bench.host.bus.read(regs.FDEBUG) & 0x1111111 == 0


@pytest.mark.parametrize("sm", range(4))
@pytest.mark.parametrize("spi", [False, True])
def test_twenty_each_way(sm, spi):
    bench, c, port = setup(spi=spi, sm=sm)
    first = bytes(range(20))
    second = bytes(range(199, 179, -1))
    port.arm(second)
    assert c.transfer(first) == second
    assert all(c.miso_driven)
    assert bench.host.rx_level(sm) == 4
    assert bench.host.tx_level(sm) == 0
    assert port.poll() == (first, 0, 0)
    assert c.miso() is None
    port.arm(b"OK")
    assert c.transfer(first) == b"OK" + b"\xff" * 18
    assert port.poll() == (first, 0, 0)


@pytest.mark.parametrize("extra", [1, 16, 48])
def test_overflow(extra):
    b, c, port = setup()
    port.arm()
    c.select()
    assert c.bits(0, n=160) == (1 << 160) - 1
    b.run(100)
    assert c.miso() is None
    c.bits(0, n=extra)
    assert not any(c.miso_driven[-extra:])
    c.select(False)
    with pytest.raises(BufferError):
        port.poll()
    port.arm(b"\x5a")
    assert c.transfer(b"\x3f") == b"\x5a"
    assert port.poll() == (b"\x3f", 0, 0)


def test_pauses_around_a_word_boundary():
    b, c, port = setup()
    message = bytes.fromhex("55 11 f8 64 a7")
    tx = bytes.fromhex("5a 3e 77 0e 80")
    for pause in range(52):
        for high in (False, True):
            port.arm(tx)
            c.select()
            got = c.bits(held(message, 31), n=31)
            got = (got << 1) | c.bits(message[3], n=1,
                                      pause_low=0 if high else pause,
                                      pause_high=pause if high else 0)
            got = (got << 8) | c.bits(message[4])
            c.select(False)
            assert got == int.from_bytes(tx, "big"), (pause, high)
            assert port.poll() == (message, 0, 0)


def test_bad_configuration_and_busy():
    b, c, port = setup()
    for args in [(0, 4, 5), (0, 6, 3), (4, 2, 0), (0, 3, 10)]:
        with pytest.raises(ValueError):
            Burst(b.host, *args)
    with pytest.raises(ValueError):
        port.arm(bytes(21))
    with pytest.raises(RuntimeError):
        port.poll()
    port.arm()
    with pytest.raises(RuntimeError):
        port.arm()
    c.select()
    c.bits(0, n=7)
    assert port.poll() is None
    c.select(False)
    assert port.poll() == (b"", 7, 0)
