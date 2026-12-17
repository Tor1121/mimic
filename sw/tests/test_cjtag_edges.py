"""Clock the target through the pads with every half-period chosen independently."""
import random

import pytest

from mimic import regs as R
from mimic.drivers.cjtag import CjtagTarget
from mimic.sim import Sim
from test_jtag_store import TwoBitTap

CODE = 0xa3076b15


class Probe:
    def __init__(self, seed=None, code=CODE, clk=0, data=1):
        self.rng = random.Random(seed) if seed is not None else None
        self.clock, self.data = 1 << clk, 1 << data
        self.b = Sim()
        self.b.pads_in = self.data
        self.target = CjtagTarget(self.b.host, clk, data, code)
        self.hold(0, 1)

    def hold(self, clk, data, size=None):
        n = size or (self.rng.randint(10, 67) if self.rng else 10)
        self.b.pads_in = self.clock * clk | self.data * data
        self.b.run(n)
        assert self.b.oe[-n:] == [0] * n

    def connect(self, activation=0x310):
        self.hold(1, 1)
        for i in range(10):
            self.hold(1, i & 1, 5)
        for _ in range(24):
            self.hold(0, 1)
            self.hold(1, 1)
        self.hold(0, 0)
        self.hold(1, 0)
        for i in range(7):
            self.hold(1, 1 - (i & 1), 5)
        for bit in range(11, -1, -1):
            value = activation >> bit & 1
            self.hold(0, value)
            self.hold(1, value)

    def exchange(self, tms, tdi=0, pause=None):
        for bit in (tdi ^ 1, tms):
            self.hold(0, bit)
            self.hold(1, bit)
        # Neither of the two probe slots may overlap with the response.
        low, high = (self.rng.randint(10, 68) for _ in range(2)) if self.rng else (10, 10)
        if pause == 0:
            low = 1200
        if pause == 1:
            high = 1200
        b = self.b
        b.pads_in = self.data * tms
        start = len(b.out)
        b.run(low)
        rise = len(b.out)
        assert b.oe[-1] == self.data, (b.pc[-1], b.oe[start:])
        result = int(bool(b.out[-1] & self.data))
        b.pads_in = self.clock | result * self.data
        b.run(high)
        first = b.oe.index(self.data, start)
        end = b.oe.index(0, first)
        assert start < first <= rise - 4, (first - start, low)
        # Sim records the outputs after each clock. Three high-phase
        # samples stay driven. The fourth is already released.
        assert end - rise == 3, (end - rise, b.pc[start:start + 30])
        assert set(b.oe[first:end]) == {self.data}
        assert set(b.oe[end:]) == {0}
        assert set(int(bool(p & self.data)) for p in b.out[first:end]) == {result}
        return result

    def scan(self, ir, data, width):
        self.exchange(1)
        if ir:
            self.exchange(1)
        self.exchange(0)
        self.exchange(0)
        result = 0
        for i in range(width):
            result |= self.exchange(int(i == width - 1), data >> i & 1) << i
        self.exchange(1)
        self.exchange(0)
        return result


@pytest.mark.parametrize("seed", [None, 83])
def test_cjtag_reads_and_shifts_data(seed):
    p = Probe(seed)
    p.connect()
    assert p.scan(False, 0x98765432, 64) == (0x98765432 << 32) | CODE
    assert p.scan(True, 3, 2) == 1
    assert p.scan(False, 0x51, 8) == 0xa2
    for _ in range(5):
        p.exchange(1)
    p.exchange(0)
    assert p.scan(False, 0, 32) == CODE
    p.target.stop()
    assert not p.b.model.sm_enable and not p.b.model.pads_oe
    assert p.b.bus.read(R.STREAM_RX) == 0


def test_cjtag_can_pause_in_both_tdo_phases():
    p = Probe(93, clk=7, data=0)
    p.connect()
    for tms in (1, 0, 0):
        p.exchange(tms)
    bits = [p.exchange(int(i == 31), pause=i if i < 2 else None) for i in range(32)]
    assert sum(bit << i for i, bit in enumerate(bits)) == CODE


def test_cjtag_every_transition():
    rng = random.Random(11)
    p = Probe(37, clk=4, data=5)
    p.connect()
    ref = TwoBitTap(CODE)
    ref.state, ref.ir = "RTI", 1
    seen = set()
    for _ in range(800):
        tms, tdi = rng.getrandbits(1), rng.getrandbits(1)
        ref.step(0, tms, tdi)
        seen.add((ref.state, tms))
        want = ref.tdo if ref.state in ("ShDR", "ShIR") else 1
        assert p.exchange(tms, tdi) == want
        ref.step(1, tms, tdi)
    assert len(seen) == 32


def test_bad_activation_never_drives():
    for i in range(12):
        p = Probe()
        p.connect(0x310 ^ (1 << i))
        for _ in range(9):
            p.hold(0, 1)
            p.hold(1, 1)
        assert p.b.bus.read(R.IRQ) & 3 == 2


def test_invalid_settings():
    b = Sim()
    start = b.model.cycle
    for args in [(0, 0, CODE), (0, 8, CODE), (16, 1, CODE), (0, 2, 2), (0, 2, 2**32 + 1)]:
        with pytest.raises(ValueError):
            CjtagTarget(b.host, *args)
    assert b.model.cycle == start
