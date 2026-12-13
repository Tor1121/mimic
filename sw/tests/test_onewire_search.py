"""Standard speed slots (DS2401 data sheet), tree walk from 1-Wire
application note 187. Only the simulated neighbours know their ROMs."""
import pytest

import sigrok
from mimic.asm import assemble
from mimic.drivers.onewire_device import OneWireDevice, rom_code
from util import Bench, EXAMPLES

PIN = 3
PROGS = assemble((EXAMPLES / "onewire_device.pio").read_text() +
                 "\n" + (EXAMPLES / "onewire_search.pio").read_text())


def code(serial, family=1):
    return int.from_bytes(rom_code(family, serial), "little")


ROM = code(0xABCD00FF0010)


class Master:
    def __init__(self, neighbours=()):
        self.neighbours = neighbours
        self.low = False
        self.b = Bench(pads=self.pads)
        self.dev = OneWireDevice(self.b.host, 0, PROGS, PIN, 1e6, ROM.to_bytes(8, "little"))
        self.b.run(30)

    def pads(self):
        if hasattr(self, "b") and self.b.oe and self.b.oe[-1] & (1 << PIN):
            assert not self.b.out[-1] & (1 << PIN)
            return 0
        return 0 if self.low else 1 << PIN

    def pulse(self, low, total):
        start = len(self.b.out)
        self.low = True
        self.b.run(low)
        self.low = False
        self.b.run(total - low)
        return start

    def slot(self, bit=1, peer=1):
        t = self.pulse(60 if not bit else 35 if not peer else 6, 70)
        return self.b.inp[t + 15] >> PIN

    def start(self, cmd=0xF0):
        t = self.pulse(480, 1060)
        assert self.b.inp[t + 550] == 0
        for k in range(8):
            self.slot(cmd >> k & 1)

    def search(self):
        # Traverse zero first at a discrepancy, remember the unvisited
        # branch. Only the sampled bus pair informs the master's choice.
        pending = [[]]
        while pending:
            path = pending.pop()
            self.start()
            active = self.neighbours
            for k in range(64):
                bits = [n >> k & 1 for n in active]
                yes = self.slot(peer=all(bits))
                no = self.slot(peer=not any(bits))
                assert (yes, no) != (1, 1)
                if k == len(path):
                    if not (yes or no):
                        pending.append(path + [1])
                    path.append(yes)
                choice = path[k]
                self.slot(choice)
                active = [n for n in active if n >> k & 1 == choice]
            yield sum(v << k for k, v in enumerate(path))


def test_search_among_devices_sharing_short_and_long_prefixes():
    others = [code(4, 0x28), code(0xABCD00FF0011), code(0x2BCD00FF0010)]
    m = Master(others)
    assert sorted(m.search()) == sorted(others + [ROM])
    assert m.dev.commands() == [0xF0] * 4


def test_disagreement_silences_until_reset_and_read_rom_still_works():
    m = Master()
    m.start()
    assert (m.slot(), m.slot()) == (1, 0)
    m.slot(0)
    assert [m.slot() for _ in range(12)] == [1] * 12
    m.start(0x33)
    assert sum(m.slot() << k for k in range(64)) == ROM
    m.start(0xCC)
    assert all(m.slot() for _ in range(8))
    assert m.dev.commands() == [0xF0, 0x33, 0xCC]


def test_reset_in_each_slot_and_long_pauses():
    m = Master()
    for count in range(3):
        m.start()
        for _ in range(count):
            m.slot()
    m.start()
    for k in range(64):
        bit = ROM >> k & 1
        assert m.slot() == bit
        if k == 31:
            m.b.run(1500)
        assert m.slot() == 1 - bit
        m.slot(bit)
    assert m.slot() == m.slot() == 1


@pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
def test_sigrok_search():
    m = Master()
    assert list(m.search()) == [ROM]
    out = sigrok.decode([x >> PIN for x in m.b.inp], 1_000_000, "onewire_link:owr=0,onewire_network",
                        channels=1, idle=1, lead=10)
    assert "Reset/presence: true" in out and "ROM command: 0xf0 'Search ROM'" in out
    assert out[-1].lower().replace(" ", "") == "rom:0x%016x" % ROM
