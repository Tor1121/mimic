"""Chosen HD44780U (LCD-II) Dot Matrix Liquid Crystal Display Controller/Driver.
Hitachi (maker), PDF created 1997-03-27, Table 6, Figures 26-28.
https://hamblen.ece.gatech.edu/UP3/HD44780u.pdf
"""
import random

import pytest

from mimic.asm import assemble
from mimic.drivers.hd44780 import Lcd, prepare_status
from mimic.sim import Sim
from util import EXAMPLES


def capture(data, status, faulty=False):
    source = (EXAMPLES / "hd44780.pio").read_text()
    if faulty:
        source = source.replace("out pins, 6", "out pins, 4")
    # A display presents one status nibble for each rising read strobe.
    reads = iter([status >> 4, status & 15])
    value = 0

    def display():
        nonlocal value
        if len(sim.out) >= 2 and sim.out[-1] & 96 == 96 and not sim.out[-2] & 64:
            value = next(reads)
        return value

    sim = Sim(pads=display)
    lcd = Lcd(sim.host, 0, assemble(source)['lcd_host'], clk_hz=250000)
    lcd.initialize()
    for b in data:
        lcd.write(b)
    sim.run(700)
    result = lcd.status()
    sim.run(10)
    return sim, result


def judge(sim, data):
    # Latch writes on falling E. Check setup, hold, and execution delays.
    edges = [i for i in range(1, len(sim.out)) if sim.out[i-1] & 64 and not sim.out[i] & 64]
    assert len(edges) == 16 + 2 * len(data)
    for i in edges:
        assert sim.out[i-2] == sim.out[i-1] == sim.out[i] | 64
        assert sim.oe[i] & 127 == (112 if sim.out[i] & 32 else 127)
    assert edges[0] * 4 > 15000
    for a, b, delay in zip(edges, edges[1:], [4100, 100, 37]):
        assert (b-a)*4 > delay
    assert (edges[10] - edges[9])*4 > 1520
    writes = [sim.out[i] & 63 for i in edges[:-2]]
    assert writes[:4] == [3, 3, 3, 2]
    assert [x >> 4 for x in writes[4:]] == [0]*10 + [1]*(2*len(data))
    decoded = bytes(((a & 15) << 4) | (b & 15) for a, b in zip(writes[4::2], writes[5::2]))
    assert decoded == bytes.fromhex('28 08 01 06 0c') + data
    assert all(sim.out[i] & 48 == 32 for i in edges[-2:])


@pytest.mark.parametrize("seed", [81, 82, 83])
def test_lcd(seed):
    rng = random.Random(seed)
    data, status = rng.randbytes(5), rng.randrange(256)
    sim, result = capture(data, status)
    judge(sim, data)
    assert result == status


def test_missing_rs():
    sim, _ = capture(b'X', 0, faulty=True)
    with pytest.raises(AssertionError):
        judge(sim, b'X')


def test_display_status():
    sim = Sim()
    prog = assemble((EXAMPLES / "hd44780.pio").read_text())['lcd_status']
    prepare_status(sim.host, 0, prog, 0xa7, clk_hz=40e6)
    for nibble in (10, 7):
        sim.pads_in = 32
        sim.run(8)
        sim.pads_in = 96
        sim.run(6)  # 150 ns after E rises
        assert sim.oe[-1] & 15 == 15 and sim.out[-1] & 15 == nibble
        sim.run(58)
        sim.pads_in = 32
        sim.run(8)
        assert not sim.oe[-1] & 15
