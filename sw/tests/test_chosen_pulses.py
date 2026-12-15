"""Chosen protocols. Independent falling-edge judges, no sigrok decoders.

ArduPPM (PPM Encoder) V2.3.17, 2013-12-16, encoder maker's timing
definitions (negative pulses, PPM_PERIOD after the ninth pre-pulse):
https://github.com/ArduPilot/ardupilot/blob/ArduCopter-3.2.1/Tools/ArduPPM/Libraries/PPM_Encoder.h
TI, Multi-Channel SAE-J2716 (SENT) Decoder Using NHET, July 2010,
https://www.ti.com/lit/pdf/sprab22 (third party), §§1.2 and 2.7.1.
"""
import random

import pytest

from mimic.asm import assemble_one
from mimic.drivers.ppm_sum import PpmRx, PpmTx
from mimic.drivers.sent import SentRx, SentTx
from mimic.sim import Sim
from util import EXAMPLES, example


def capture(tx, args, duration, faulty=False):
    source = (EXAMPLES / 'pulse_pair.pio').read_text()
    if faulty:
        source = source.replace('set pins, 0', 'set pins, 0 [3]')
    sim = Sim()
    sim.pads_in = 1
    sender = tx(sim.host, 0, assemble_one(source), 0, 1e6)
    sender.send(*args)
    sender.send(*args)
    sim.run(duration)
    return sim.line(0)


def receive(rx, wave):
    samples = iter([1] * 80 + [x for x in wave for _ in range(2)])
    sim = Sim(pads=lambda: next(samples, 1))
    return rx(sim.host, 0, example("fall_period"), 0, 2e6).receive()


def intervals(wave, count, low):
    falls = [i for i in range(1, len(wave)) if wave[i-1] and not wave[i]]
    assert len(falls) > count
    for i in falls[:count]:
        assert wave.index(1, i) - i == low
    return [b-a for a, b in zip(falls[:count], falls[1:])]


def judge_ppm(wave, channels):
    periods = intervals(wave, 9, 400)
    assert periods[:-1] == channels
    assert periods[-1] - 400 == 22500 - 8 * 1500


def judge_sent(wave, header, byte):
    periods = intervals(wave, 5, 15)
    assert periods[0] == 56 * 3
    assert all(t % 3 == 0 and 36 <= t <= 81 for t in periods[1:])
    h, hi, lo, crc = [t // 3 - 12 for t in periods[1:]]
    assert (h, hi * 16 + lo) == (header, byte)
    # Polynomial long division, seed followed by the twelve protected bits.
    dividend = (5 << 12) | (h << 8) | byte
    while dividend >= 16:
        dividend ^= 0b11101 << (dividend.bit_length() - 5)
    assert crc == dividend


@pytest.mark.parametrize("seed", [41, 42, 43])
def test_ppm(seed):
    rng = random.Random(seed)
    channels = [rng.randint(900, 2100) for _ in range(8)]
    wave = capture(PpmTx, (channels,), 3000)
    judge_ppm(wave, channels)
    assert receive(PpmRx, wave) == channels


@pytest.mark.parametrize("seed", [51, 52, 53])
def test_sent(seed):
    rng = random.Random(seed)
    args = rng.randrange(16), rng.randrange(256)
    wave = capture(SentTx, args, 600)
    judge_sent(wave, *args)
    assert receive(SentRx, wave) == args


@pytest.mark.parametrize("tx,judge,args,duration", [
    (PpmTx, judge_ppm, ([1500]*8,), 3000),
    (SentTx, judge_sent, (0, 42), 600),
])
def test_long_mark(tx, judge, args, duration):
    wave = capture(tx, args, duration, faulty=True)
    with pytest.raises(AssertionError):
        judge(wave, *args)
