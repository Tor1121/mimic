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


def test_reset_aborts_read_rom_and_allows_another_read():
    m = Master()
    m.start(0x33)
    for _ in range(5):
        m.slot()
    m.start(0x33)
    assert sum(m.slot() << k for k in range(64)) == ROM


def test_reset_discards_partial_command():
    m = Master()
    m.pulse(480, 960)
    m.slot()
    m.slot()
    m.start()
    assert (m.slot(), m.slot()) == (1, 0)
    assert m.dev.commands() == [0xF0]


@pytest.mark.parametrize("extra", [0, 1])
def test_search_short_slots(extra):
    # DS2401 standard speed. The command machine needs 2 us of recovery
    # and 2 us for write-one. Search reads may start with just 1 us low.
    # Exercise both phases of short slots and look 15 us from each fall.
    m = Master()
    m.pulse(480, 960)
    for k in range(8):
        if 0xF0 >> k & 1:
            m.pulse(2, 61)
        else:
            m.pulse(60, 62)
    for k in range(64):
        bit = ROM >> k & 1
        for expected in (bit, 1 - bit):
            t = m.pulse(1, 61 + extra)
            assert m.b.inp[t + 15] >> PIN == expected
        # Leave 3 us after a zero before the next 1 us read pulse.
        m.pulse(1 if bit else 60, (61 if bit else 63) + extra)
    assert m.dev.commands() == [0xF0]


def test_search_after_a_neighbours_long_zero():
    # A neighbour may hold a read zero through the 15 us data window
    # and take another 45 us to release. Allow 1 us recovery, then use
    # minimum-length read and write-one pulses. Our ROM begins 1, 0, 0.
    m = Master()
    m.start()
    m.pulse(60, 61)                           # neighbour's zero
    t = m.pulse(1, 61)                        # our inverse zero
    assert m.b.inp[t + 15] == 0
    m.pulse(1, 61)                            # choose one
    m.pulse(60, 61)                           # two remaining devices send zero
    t = m.pulse(1, 61)
    assert m.b.inp[t + 15] >> PIN == 1
    m.slot(0)
    assert (m.slot(), m.slot()) == (0, 1)


@pytest.mark.parametrize("length", [61, 62])
def test_short_branch_choice_at_a_discrepancy(length):
    m = Master()
    m.start()
    assert m.slot() == 1
    m.pulse(60, 61)                           # a neighbour also sends inverse zero
    m.pulse(1, 61)                            # keep all devices with first bit one
    assert m.slot() == 0
    m.pulse(60, length)                       # neighbour's second bit is one
    m.pulse(1, 61)                            # choose it, our device must drop out
    assert (m.slot(peer=0), m.slot()) == (0, 1)


@pytest.mark.parametrize("recovery", range(1, 6))
def test_search_read_after_write_zero(recovery):
    # DS2401 standard speed permits 1 us recovery and a 1 us read low.
    # The first choices are one then zero. Bit three must read zero.
    # Continue through the word boundary and the last ROM bit.
    m = Master()
    m.start()
    for k in range(64):
        bit = ROM >> k & 1
        for expected in (bit, 1 - bit):
            at = m.pulse(1, 61)
            assert m.b.inp[at + 15] >> PIN == expected, (k, expected)
        m.pulse(1 if bit else 60, 61 if bit else 60 + recovery)
    assert (m.slot(), m.slot()) == (1, 1)
