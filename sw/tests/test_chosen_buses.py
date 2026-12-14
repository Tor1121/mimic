"""Chosen ADB and Joybus. No installed sigrok decoder for either bus.

Apple Technical Note HW01, ADB - The Untold Story: Space Aliens Ate My
Mouse (maker, 1998-09-28), open collector and Tlt:
https://developer.apple.com/library/archive/technotes/hw/hw_01.html
TMK adb.c, Communication (third party, revision 2022-05-20):
https://github.com/tmk/tmk_keyboard/blob/master/tmk_core/protocol/adb.c

N64brew, Joybus Protocol (third party, edited 2026-10-05), Operation
and Controller State: https://n64brew.dev/wiki/Joybus_Protocol
Bit widths and bit order also from Gamecube_N64.c (third party, revision
2021-07-12), https://github.com/NicoHood/Nintendo/blob/master/src/Gamecube_N64.c
"""
import random

import pytest

from mimic.asm import assemble
from mimic.drivers.adb import Adb
from mimic.drivers.joybus import Joybus
from mimic.sim import Sim
from util import EXAMPLES


def capture(name, value, faulty=False):
    source = (EXAMPLES / (name + '.pio')).read_text()
    if faulty:
        if name == 'joybus':
            source = source.replace('set pindirs, 0 [9]', 'set pindirs, 0 [6]')
        else:
            source = source.replace('set pindirs, 1 [31]', 'set pindirs, 1 [24]', 1)
    programs = assemble(source)

    # Connect the two pads through a pull-up. Neither end drives a high.
    sim = Sim(pads=lambda: 0 if sim.oe and sim.oe[-1] & 3 else 3)
    if name == 'joybus':
        dev = Joybus(sim.host, 1, programs[name], 1, True, 4e6)
        host = Joybus(sim.host, 0, programs[name], 0, False, 4e6)
        dev.prepare(value)
        result = host.poll()
    else:
        dev = Adb(sim.host, 1, programs['adb_device'], 1, 1e6)
        host = Adb(sim.host, 0, programs['adb_controller'], 0, 1e6)
        dev.prepare(value)
        result = host.talk()
    sim.run(160)
    assert all(not (o & e & 3) and e & 3 != 3 for o, e in zip(sim.out, sim.oe))
    return sim.inp, result


def judge(wave, name, value):
    falls = [i for i in range(1, len(wave)) if wave[i-1] and not wave[i]]
    widths = [wave.index(3, i) - i for i in falls]
    if name == 'adb':
        assert len(falls) == 28
        assert widths[0] == 800 and falls[1] - falls[0] == 865
        assert 140 <= falls[10] - falls[9] - widths[9] <= 260
        assert widths[9:11] == [65, 35] and widths[-1] == 65
        spans = (falls[1:10], falls[10:])
        cmd, data = widths[1:9], widths[11:-1]
        period, one, zero = 100, 35, 65
        opcode = 0x2c
    else:
        assert len(falls) == 42
        assert widths[8] == widths[-1] == 4
        assert falls[9] - falls[8] >= 12
        spans = (falls[:9], falls[9:])
        cmd, data = widths[:8], widths[9:-1]
        period, one, zero = 16, 4, 12
        opcode = 1
    for span in spans:
        assert all(b-a == period for a, b in zip(span, span[1:]))
    for pulses, expected in ((cmd, opcode), (data, value)):
        assert set(pulses) <= {one, zero}
        assert int(''.join('1' if t == one else '0' for t in pulses), 2) == expected


@pytest.mark.parametrize('name', ['adb', 'joybus'])
@pytest.mark.parametrize('seed', [71, 72, 73])
def test_poll(name, seed):
    value = random.Random(seed).getrandbits(16 if name == 'adb' else 32)
    wave, result = capture(name, value)
    judge(wave, name, value)
    assert result == value


@pytest.mark.parametrize('name', ['adb', 'joybus'])
def test_wrong_width(name):
    wave, _ = capture(name, 0x5555, faulty=True)
    with pytest.raises(AssertionError):
        judge(wave, name, 0x5555)
