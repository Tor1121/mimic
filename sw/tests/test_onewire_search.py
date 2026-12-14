"""A 1-Wire master looks for an unknown code, including on a shared bus."""
import pytest

from mimic.drivers.onewire_device import OneWireDevice, crc8, rom_code
from mimic.sim import Sim
from test_onewire_device import DEV, PROGS, ROM


class Bus:
    def __init__(self, code=ROM, clocks=1, short=False, sm=0):
        self.scale, self.short, self.low = clocks, short, False
        self.sim = Sim(pads=self.pads)
        self.device = OneWireDevice(self.sim.host, sm, PROGS, DEV, clocks * 1e6, code, search=True)
        self.run(10)

    def pads(self):
        m = self.sim.model
        assert not m.pads_oe & m.pads_out & (1 << DEV)
        return 0 if self.low or m.pads_oe & (1 << DEV) else 1 << DEV

    def run(self, us, low=False):
        self.low = low
        self.sim.run(us * self.scale)

    def reset(self):
        self.run(480, True)
        self.run(480)
        levels = [int(bool(v & (1 << DEV))) for v in self.sim.inp[-480 * self.scale:]]
        assert 15 * self.scale <= levels.index(0) <= 60 * self.scale
        assert 60 * self.scale <= levels.count(0) <= 240 * self.scale

    def slot(self, bit=1, other=1):
        t = len(self.sim.inp)
        low = (1 if self.short else 6) if bit else 60
        if not other:
            low = 30
        self.run(low, True)
        self.run((61 if self.short else 70) - low)
        return (self.sim.inp[t + 15 * self.scale] >> DEV) & 1

    def command(self, command):
        self.reset()
        for k in range(8):
            self.slot((command >> k) & 1)

    def read(self, n):
        return sum(self.slot() << k for k in range(n))


@pytest.mark.parametrize("clocks,short", [(1, False), (1, True), (3, True)])
def test_read_then_discover_without_the_host(clocks, short):
    b = Bus(clocks=clocks, short=short)
    b.command(0x33)
    assert b.read(64).to_bytes(8, "little") == ROM
    b.command(0xF0)
    found = 0
    for k in range(64):
        answer = b.slot()
        assert b.slot() != answer
        if k == 31:
            b.run(3000)                       # no watchdog on a long high
        b.slot(answer)
        found |= answer << k
    assert found.to_bytes(8, "little") == ROM
    assert b.read(4) == 15
    assert b.device.commands() == [0x33, 0xF0]


def test_find_every_device_by_following_both_branches():
    # Two other devices pull the same wire down. One has the same first
    # 32 bits. The master explores a zero branch first, saving each one
    # branch for a new pass. It has no list of the codes to look for.
    b = Bus(sm=1)
    others = [rom_code(1, 0x1000123456AB), rom_code(0x28, 0xDEADBEEF)]
    todo, found = [[]], []
    while todo:
        prefix = todo.pop()
        live = [int.from_bytes(d, "little") for d in others]
        b.command(0xF0)
        code = 0
        for k in range(64):
            bit = b.slot(other=all(d & 1 for d in live))
            complement = b.slot(other=all(not d & 1 for d in live))
            assert (bit, complement) != (1, 1)
            if k < len(prefix):
                choice = prefix[k]
            else:
                if bit == complement:
                    todo.append([(code >> i) & 1 for i in range(k)] + [1])
                choice = bit
            b.slot(choice)
            code |= choice << k
            live = [d >> 1 for d in live if d & 1 == choice]
        found.append(code.to_bytes(8, "little"))
        assert crc8(found[-1]) == 0
        assert len(found) <= 3
    assert sorted(found) == sorted([ROM] + others)


@pytest.mark.parametrize("slots", [0, 1, 2])
def test_reset_during_any_of_the_three_slots(slots):
    b = Bus(short=True)
    b.command(0xF0)
    b.read(slots)
    b.command(0xF0)
    assert (b.slot(), b.slot()) == (1, 0)
    b.slot(0)                                  # deselect it
    assert b.read(12) == 0xFFF
    b.command(0x33)
    assert b.read(64).to_bytes(8, "little") == ROM
    b.command(0xCC)
    assert b.read(4) == 15
    assert b.device.commands() == [0xF0, 0xF0, 0x33, 0xCC]
