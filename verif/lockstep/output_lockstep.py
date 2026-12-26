# SPDX-License-Identifier: Apache-2.0
"""Randomize the new modes on top of the original clock-by-clock checker."""
import random
from collections import Counter

import cocotb
from mimic import regs as R
from stimulus import Stimulus
from test_lockstep import start, u


@cocotb.test()
async def live_changes(dut):
    ls = await start(dut)
    core = dut.dut
    machines = [core.g_sm[i].u_sm for i in range(4)]
    rng = random.Random(0xd3051)
    counters = Counter()
    exec_at = [R.sm_reg(i, R.SM_EXECCTRL) for i in range(4)]

    async def edge(pads=0, op=None, peek=R.PIO_COMPAT, mid=None):
        await ls.step(pads, op, peek, mid)
        assert u(core.pio_compat) == ls.model.pio_compat
        for i, sm in enumerate(ls.model.sm):
            rtl = machines[i]
            assert u(rtl.cfg_execctrl) == sm.execctrl
            # Disabled data flops are don't-care state in the hardware.
            claim = bool(u(rtl.held_valid) and sm.sticky)
            assert claim == bool(sm.held), (ls.cycles, i, op, claim, sm.held)
            if claim:
                assert (u(rtl.held_dir), u(rtl.held_set), u(rtl.held_data)) == sm.held
                counters["claim"] += 1
                counters["direction"] += sm.held[0]
                counters["set"] += sm.held[1]
            eff = ls.model.last[i]
            if eff.nxt.get("held") == ():
                counters["release"] += 1

    for k in range(4):
        await ls.reset()
        stim = Stimulus(103 + k)
        await edge(op=("w", R.PIO_COMPAT, 15))
        for op in stim.setup():
            if op[0] == "w" and op[1] in exec_at:
                op = ("w", op[1], op[2] | (rng.randrange(32) << 19) | 0x60000)
            await edge(op=op)
        for t in range(1024):
            pads, op, peek, mid = stim.cycle()
            sm = (t // 32) % 4
            slot = t % 32
            # Include back-to-back host commands, ignored writes in the
            # sequencer window and a feature clear at a configuration edge.
            if slot == 0:
                op = ("w", R.PIO_COMPAT, 1 | rng.getrandbits(4))
            elif slot in (1, 26):
                op = ("w", exec_at[sm], stim.execctrl() | (t // 32 << 19) | 0x60000)
            elif slot == 27 and t & 64:
                op = ("w", R.PIO_COMPAT, 0)
            elif slot in (5, 9, 13, 17, 21):
                word = rng.choice([0xe000 | rng.randrange(32), 0xe080 | rng.randrange(32),
                                   0xa00b, 0xa0fb, 0x6000 | rng.randrange(32),
                                   0x6080 | rng.randrange(32), 0x80a0, 0x2000, 0xe72b])
                op = ("w", R.sm_reg(sm, R.SM_INSTR), word)
            elif slot == 10:
                op = ("w", R.sm_reg(sm, R.SM_PINCTRL), stim.pinctrl())
            elif slot == 15:
                op = ("w", R.sm_reg(sm, R.SM_TXF), rng.getrandbits(32))
            elif slot == 7:
                op = ("r", exec_at[sm])
            await edge(pads, op, peek, mid)
    dut._log.info("output modes %d clocks, %s", ls.cycles, counters)
    for key in ("claim", "direction", "set", "release"):
        assert counters[key] > 0, key


@cocotb.test()
async def line_coder_enables(dut):
    """OUT_EN_SEL 0 and 1 with the line coder sending: the enable bit is the
    level on the first line for 0 and on the second for 1. A fault that took
    the first level for both went unnoticed before this test."""
    ls = await start(dut)
    rng = random.Random(665)
    seen = Counter()

    async def write(reg, value):
        await ls.write(reg, value)
        await ls.step()
        await ls.step()

    await write(R.PIO_COMPAT, 1 << R.PIO_COMPAT_OUTPUTS_LSB)
    for select in (0, 1):
        for nrzi in (0, 1):
            await write(R.CODER_CTRL, nrzi)
            await write(R.sm_reg(1, R.SM_EXTCTRL), 1 << R.EXTCTRL_CODER_LSB)
            await write(R.sm_reg(1, R.SM_PINCTRL), 2 << R.PINCTRL_OUT_COUNT_LSB | 2 << R.PINCTRL_OUT_BASE_LSB
                        | 2 << R.PINCTRL_SET_COUNT_LSB | 2 << R.PINCTRL_SET_BASE_LSB)
            await write(R.sm_reg(1, R.SM_INSTR), 0xE083)             # drive both lines
            await write(R.sm_reg(1, R.SM_EXECCTRL), R.EXECCTRL_RESET | 1 << R.EXECCTRL_INLINE_OUT_EN_LSB
                        | select << R.EXECCTRL_OUT_EN_SEL_LSB)
            for _ in range(60):
                await write(R.sm_reg(1, R.SM_INSTR), 0xE000 | rng.randrange(4))   # any level first
                await write(R.sm_reg(1, R.SM_INSTR), 0xA0E0 | rng.choice((3, 0xB)))  # OSR all zeros or ones
                await write(R.sm_reg(1, R.SM_INSTR), 0x6001)         # one coded bit
                seen[select, ls.model.pads_out >> 2 & 3] += 1
    dut._log.info("line coder enables %s", dict(sorted(seen.items())))
    assert all(sum(n for (s, _), n in seen.items() if s == select) == 120 for select in (0, 1))
    assert len(seen) >= 6
