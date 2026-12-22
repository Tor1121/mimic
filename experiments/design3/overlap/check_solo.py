# SPDX-License-Identifier: Apache-2.0
"""Cross-check the self-timed transmitter with an independent line reader."""
import random

import pytest

from experiments.design2.ethernet48.line48 import sample_frame
from mimic.sim import Sim
from solo import Solo


@pytest.mark.parametrize("size", [60, 61, 62, 63, 64, 513, 514, 1513, 1514])
def test_one_frame(size):
    body = random.Random(size).randbytes(size)
    sim = Sim()
    port = Solo(sim.host, body)
    sim.run(100)
    start = len(sim.out)
    sim.pads_in = 1 << 7
    sim.run(8)
    sim.pads_in = 0
    sim.run(ceil_clocks(size) + 100)
    wave = [v >> 4 & 3 for v, e in zip(sim.out[start:], sim.oe[start:]) if e & 0x30]
    assert wave and wave.index(next(x for x in wave if x)) == 7
    assert sample_frame(wave[6:]) == body
    assert port.sent()
    assert port.words == (size + 13) // 2


def ceil_clocks(size):
    return ((size+12)*8*24+4)//5
