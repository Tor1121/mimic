"""Read UART bytes separately on each wire without looking at the program state."""
import random

import pytest

from lanes import ParallelTx, PADS, words
from mimic import regs
from mimic.sim import Sim


def read_wire(trace, bit, count, *, consecutive=True):
    data = []
    starts = []
    pos = 0
    for _ in range(count):
        pos = trace.index(0, pos)
        starts.append(pos)
        bits = trace[pos:pos + bit * 10:bit]
        assert len(bits) == 10 and bits[0] == 0 and bits[9] == 1
        data.append(sum(v << k for k, v in enumerate(bits[1:9])))
        for index, level in enumerate(bits):
            t = pos + index * bit
            assert trace[t:t + bit] == [level] * bit
        pos += 10 * bit
    if consecutive:
        assert starts == [starts[0] + bit * 10 * k for k in range(count)]
    assert all(trace[pos:])
    return bytes(data), starts


def check(pins, expected, out, oe, bit, *, consecutive=True):
    assert oe and all(v == sum((1 << p) for p in pins if p < 8) for v in set(oe))
    starts = None
    for pin, message in zip(pins, expected, strict=True):
        wire = [(v >> pin) & 1 for v in out]
        got, times = read_wire(wire, bit, len(message), consecutive=consecutive)
        assert got == message
        if starts is None:
            starts = times
        assert times == starts
    assert starts[0] > 0
    return starts


@pytest.mark.parametrize("spi", [False, True])
@pytest.mark.parametrize("sm,first,n,bit", [(0, 0, 5, 417), (1, 0, 15, 4),
                                           (2, 5, 8, 11), (3, 12, 4, 8)])
def test_two_from_each_queue(spi, sm, first, n, bit):
    sim = Sim(spi=spi)
    port = ParallelTx(sim.host, first, n, bit, sm)
    assert port.pins == PADS[PADS.index(first):][:n]
    data = [bytes([pin * 17, 255 - pin * 17]) for pin in port.pins]
    start = len(sim.out)
    port.send(data)
    sim.run(25 * bit)
    check(port.pins, data, sim.out[start:], sim.oe[start:], bit)
    assert port.done()
    assert sim.host.bus.read(regs.CTRL) == 1 << sm
    assert (sim.host.bus.read(regs.FDEBUG) & 0xFFFFF) == 0


@pytest.mark.parametrize("n,size,addr,bit,spi", [(15, 128, 0, 4, False), (5, 13, 920, 9, True),
                                                 (15, 8, 0, 417, True)])
def test_store(n, size, addr, bit, spi):
    s = random.Random(191)
    sim = Sim(spi=spi)
    port = ParallelTx(sim.host, count=n, cycles=bit)
    data = [s.randbytes(size) for _ in range(n)]
    start = len(sim.out)
    port.send(data, address=addr)
    sim.run((size * 10 + 6) * bit + 48)
    check(port.pins, data, sim.out[start:], sim.oe[start:], bit)
    assert port.done()
    assert sim.host.stream_left() == (0, False)
    assert sim.host.bus.read(regs.CTRL) == 1


def test_wait_for_all_four_words():
    sim = Sim()
    port = ParallelTx(sim.host, count=15, cycles=4)
    data = [bytes([pin * 11]) for pin in port.pins]
    packed = words(port.pins, data)
    start = len(sim.out)
    sim.host.set_enabled(1)
    for word in packed[:3]:
        sim.host.put(0, word)
        sim.run(311)
    assert all((w & 0xF7FF) == 0xF7FF for w in sim.out[start:])
    sim.host.put(0, packed[3])
    sim.run(65)
    check(port.pins, data, sim.out[start:], sim.oe[start:], 4)


def test_repeat_and_busy():
    sim = Sim()
    port = ParallelTx(sim.host, cycles=17)
    data = [bytes([pin]) for pin in port.pins]
    start = len(sim.out)
    port.send(data)
    assert not port.done()
    with pytest.raises(RuntimeError):
        port.send(data)
    sim.run(240)
    assert port.done()
    port.send(data, address=1016)
    sim.run(300)
    assert port.done()
    check(port.pins, [row * 2 for row in data], sim.out[start:], sim.oe[start:], 17,
          consecutive=False)


def test_protect_host_and_storage():
    sim = Sim()
    host = sim.host
    for k in [regs.SYSCFG_HOSTNIB_R_LSB, regs.SYSCFG_IRQ_PIN_EN_LSB]:
        host.bus.write(regs.SYSCFG, 1 << k)
        with pytest.raises(ValueError, match="reserved"):
            ParallelTx(host, count=15)
    host.bus.write(regs.SYSCFG, 0)
    for first, count, cycles in [(11, 1, 4), (0, 16, 4), (0, 0, 4), (0, 1, 3)]:
        with pytest.raises(ValueError):
            ParallelTx(host, first, count, cycles)
    port = ParallelTx(host)
    for frames, addr in [([b'a'] * 6, None), ([b'a'] * 4 + [b''], None),
                         ([b'xyz'] * 5, None), ([bytes(129)] * 5, 0), ([b'a'] * 5, 1017)]:
        with pytest.raises(ValueError):
            port.send(frames, address=addr)
    assert host.bus.read(regs.CTRL) == 0
