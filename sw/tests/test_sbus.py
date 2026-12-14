"""Chosen S.BUS. Bolder Flight Systems, Sbus, Description (third party,
README revision 2022-09-29), https://github.com/bolderflight/sbus#description
Zero footer as in src/sbus.h. Check the pads independently of the receiver.
"""
import random

import pytest

import sigrok
from mimic.asm import assemble_one
from mimic.drivers.sbus import SbusRx, SbusTx
from mimic.sim import Sim
from util import EXAMPLES, example


def judge(wave, channels, flags):
    start = wave.index(1)
    data = []
    for i in range(25):
        pos = start + 96 * i
        bits = [1 - x for x in wave[pos + 4:pos + 96:8]]
        assert bits[0] == 0 and bits[10:] == [1, 1]
        assert sum(bits[1:10]) % 2 == 0
        data.append(int(''.join(map(str, bits[8:0:-1])), 2))
    assert data[0] == 15 and data[-2:] == [flags, 0]
    stream = ''.join(f'{b:08b}'[::-1] for b in data[1:23])
    assert [int(stream[i:i+11][::-1], 2) for i in range(0, 176, 11)] == channels
    if sigrok.HAVE:
        decoder = 'uart:rx=0:baudrate=100000:parity=even:stop_bits=2.0:invert_rx=yes'
        assert sigrok.decode(wave, 800000, decoder, 'uart=rx-data:rx-warnings:rx-parity-err',
                             lead=40) == [f'{x:02X}' for x in data]


def capture(prog, channels, flags):
    sim = Sim()
    tx = SbusTx(sim.host, 0, prog, 2, 800000)
    tx.send(channels, flags)
    sim.run(650)
    return sim.line(2)


@pytest.mark.parametrize("seed", [31, 32, 33])
def test_frame(seed):
    rng = random.Random(seed)
    channels = [rng.randrange(2048) for _ in range(16)]
    flags = rng.randrange(16)
    wave = capture(example("sbus_tx"), channels, flags)
    judge(wave, channels, flags)
    samples = iter([0] * 80 + wave)
    sim = Sim(pads=lambda: next(samples, 0) << 2)
    rx = SbusRx(sim.host, 1, example("sbus_rx"), 2, 800000)
    assert rx.receive() == (channels, flags)


def test_short_character():
    source = (EXAMPLES / "sbus_tx.pio").read_text()
    bad = assemble_one(source.replace("set x, 8", "set x, 7"))
    wave = capture(bad, [0] * 16, 0)
    with pytest.raises(AssertionError):
        judge(wave, [0] * 16, 0)
