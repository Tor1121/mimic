# SPDX-License-Identifier: Apache-2.0
"""Watch all old state and the new state during back-to-back host issues."""
from collections import Counter
import random

import cocotb

from mimic import isa as I, regs as R
from stimulus import Stimulus
from test_lockstep import start, u


@cocotb.test()
async def issue_over_running_code(dut):
    sim = await start(dut)
    core = dut.dut
    rng = random.Random(0xD3D2)
    n = Counter()

    async def edge(pins=0, bus=None, peek=None, mid=None):
        await sim.step(pins, bus, peek, mid)
        m = sim.model
        assert u(core.pio_compat) == m.pio_compat
        assert u(core.u_store.fair_pages) == m.fair_pages
        for i, sm in enumerate(m.sm):
            rtl = core.g_sm[i].u_sm
            assert u(rtl.cfg_execctrl) == sm.execctrl
            assert bool(u(rtl.held_valid) and sm.sticky) == bool(sm.held)
            if sm.held:
                assert (u(rtl.held_dir), u(rtl.held_set), u(rtl.held_data)) == sm.held

    for s in range(4):
        await sim.reset()
        stim = Stimulus(193 + s)
        await edge(bus=("w", R.PIO_COMPAT, 63))
        await edge(bus=("w", R.PAGE_ORDER, s % 2))
        for bus in stim.setup():
            await edge(bus=bus)
        for t in range(1024):
            pins, bus, peek, mid = stim.cycle()
            target = (t // 16) % 4
            op = R.sm_reg(target, R.SM_INSTR)
            slot = t % 16
            if slot == 0:
                # Vary each mode. Include periods of legacy queued issue.
                mode = (t // 16 + 19*s) % 64
                bus = ("w", R.PIO_COMPAT, mode)
                n["mode", mode] += 1
            elif slot == 1:
                bus = ("w", R.sm_reg(target, R.SM_EXECCTRL), stim.execctrl() | 0x60000)
            elif slot in (4, 5, 7, 10, 11, 12):
                word = rng.getrandbits(16)
                if slot == 4:
                    word = rng.choice((I.encode_pull(), I.encode_wait(1, I.WAIT_IRQ, 5),
                                       I.encode_irq(0, 1, 3), I.encode_out(I.OUT_EXEC, 16)))
                elif slot == 5:
                    word = rng.choice((0xa042, 0xe01f, 0xe09f, 0x0002, 0xa0eb))
                bus = ("w", op, word)
                m = sim.model
                if m.pio_compat & 32 and not m.hold & 1 << target:
                    n["issued", target, word >> 13] += 1
                    n["force"] += m.sm[target].forced
                    n["child"] += m.sm[target].exec_valid and not m.sm[target].forced
                    n["delayed"] += int(m.sm[target].delay != 0)
                else:
                    n["queued"] += 1
            elif slot in (6, 13):
                bus = ("r", op)
            elif slot == 8:
                bus = ("w", R.sm_reg(target, R.SM_TXF), rng.getrandbits(32))
            elif slot == 14:
                bus = ("r", R.sm_reg(target, R.SM_DBG_STATE))
            await edge(pins, bus, peek, mid)

    assert all(n["mode", j] == 4 for j in range(64))
    assert all(n["issued", i, op] for i in range(4) for op in range(8)), n
    for key in ("force", "child", "delayed", "queued"):
        assert n[key], (key, n)
    dut._log.info("Issue %d clocks, forced %d, child %d, delayed %d, queued %d",
                  sim.cycles, n["force"], n["child"], n["delayed"], n["queued"])
