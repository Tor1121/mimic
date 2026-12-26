"""Replay legacy host traffic on all four machines, with capture left off.

Run with the main model and either revision's Verilated core via -p recorder.
See docs/small-addition.md for the command. This is an equivalence workload.
The peers for the devices are random pin levels, so a WAIT may stay blocked.
"""
import os
import random

import pytest

from differential import example_programs, gen_example_case
from mimic import regs as R
from mimic.host import SMConfig
from mimic.sim import Sim


def programs(var, count):
    found = example_programs(os.environ[var])
    assert len(found) == count
    return [program for _, program in found]


ALL = programs("PIO_EXAMPLES", 34) + programs("PIO_THIRD_PARTY", 22)


@pytest.mark.parametrize("group", range(14))
@pytest.mark.parametrize("rotation", range(4))
def test_four_at_once(group, rotation):
    rng = random.Random(4 * group + rotation)
    b = Sim()
    b.host.pin_match({0: 0, 1: 1})
    b.host.pin_match({2: 1}, second=True)
    for sm in range(4):
        index = 4 * group + (sm + rotation) % 4
        case = gen_example_case(rng, index, ALL[index], 256)
        cfg = SMConfig()
        cfg.execctrl = case["execctrl"]
        cfg.pinctrl = case["pinctrl"]
        cfg.shiftctrl = case["shiftctrl"]
        b.host.load_program(case["prog"], sm)
        b.host.sm_init(sm, cfg, initial_pc=case["start"])
        b.host.put(sm, case["stream"][0])
    b.host.enable_in_sync(15)
    assert b.bus.read(R.CTRL) == 15
    debug = [R.SM_ADDR, R.SM_INSTR, R.SM_DBG_X, R.SM_DBG_Y,
             R.SM_DBG_ISR, R.SM_DBG_OSR, R.SM_DBG_STATE]
    for i in range(256):
        sm = i % 4
        b.pads_in = rng.getrandbits(16)
        b.run(4)
        b.bus.read(R.sm_reg(sm, debug[i % len(debug)]))
        b.bus.read(R.IRQ)
        if not b.host.rx_empty(sm):
            b.host.get(sm)
        if not b.host.tx_full(sm):
            b.host.put(sm, rng.getrandbits(32))
