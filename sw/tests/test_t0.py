"""Chosen ISO 7816-3 subset. Standards body ETSI TS 102 221 V18.4.0
Smart Cards, UICC-Terminal interface, Physical and logical characteristics
(2026-05), §§7.2, 11.1.18 and Annex D example 1.
https://www.etsi.org/deliver/etsi_ts/102200_102299/102221/18.04.00_60/ts_102221v180400p.pdf
"""
import random
from functools import reduce
from operator import xor

import pytest

import sigrok
from mimic.asm import assemble_one
from mimic.drivers.t0 import T0
from mimic.sim import Sim
from util import EXAMPLES, example

RESET = bytes.fromhex("3B 97 95 80 1F 42 80 31 A0 73 BE 21 15")
RESET += bytes([reduce(xor, RESET[1:])])
COMMAND = bytes.fromhex("00 84 00 00 04")


def peer(data):
    wave = []
    for b in data:
        bits = [int(x) for x in f'{b:08b}'[::-1]]
        for bit in [0] + bits + [sum(bits) % 2, 1, 1, 1]:
            wave.extend([bit] * 8)
    return wave


def judge(wave, expected):
    decoded = []
    pos = 0
    while 0 in wave[pos:]:
        pos = wave.index(0, pos)
        bits = wave[pos+4:pos+80:8]
        assert len(bits) == 10 and sum(bits) % 2 == 0
        assert wave[pos+80:pos+96] == [1]*16
        decoded.append(sum(v << i for i, v in enumerate(bits[1:9])))
        pos += 96
    assert bytes(decoded) == expected
    if sigrok.HAVE:
        out = sigrok.decode(wave, 80000, 'uart:rx=0:baudrate=10000:parity=even:stop_bits=2.0',
                            'uart=rx-data:rx-warnings:rx-parity-err', idle=1, lead=40)
        assert out == [f'{x:02X}' for x in expected]


def exchange(prog, card, data):
    response = bytes([132, *data, 144, 0])
    stimulus = [1]*1800 + peer(COMMAND) if card else [1]*120 + peer(RESET) + [1]*700 + peer(response)
    inputs = iter(x | (2 if i >= 80 else 0) for i, x in enumerate(stimulus))
    sim = Sim(pads=lambda: next(inputs, 3))
    port = T0(sim.host, 0, prog, 0, card, clk_hz=80000)
    if card:
        port.answer(data)
    else:
        assert port.ask() == data
    sim.run(800)
    assert all(not (oe & 1) or (inp & 1 and not out & 1)
               for oe, inp, out in zip(sim.oe, sim.inp, sim.out))
    wave = sim.line(0)
    if card:
        assert 16 <= wave.index(0) - 80 <= 32
    return wave, RESET + COMMAND + response


@pytest.mark.parametrize("seed", [61, 62, 63])
@pytest.mark.parametrize("card", [True, False])
def test_exchange(seed, card):
    judge(*exchange(example("t0"), card, random.Random(seed).randbytes(4)))


def test_short_guard():
    source = (EXAMPLES / 't0.pio').read_text()
    bad = assemble_one(source.replace('0 [15]', '0 [3]'))
    trace = exchange(bad, True, bytes(4))
    with pytest.raises(AssertionError):
        judge(*trace)
