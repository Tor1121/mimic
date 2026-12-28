# SPDX-License-Identifier: Apache-2.0
"""Every architectural register and each E1 state bit, after every edge."""
from collections import Counter
import random

import cocotb
from mimic import regs as R
from stimulus import Stimulus
from test_lockstep import start, u


@cocotb.test()
async def pending_words_and_writes(dut):
    sim = await start(dut)
    chip = dut.dut
    rng = random.Random(0xd3e1)
    count = Counter()

    async def edge(bus=None, pads=0, peek=R.PIO_COMPAT, mid=None):
        value = await sim.step(pads, bus, peek, mid)
        m = sim.model
        assert u(chip.pio_compat) == m.pio_compat
        assert u(chip.u_store.fair_pages) == m.fair_pages
        for i,sm in enumerate(m.sm):
            cell = chip.g_sm[i].u_sm
            assert u(cell.cfg_execctrl) == sm.execctrl
            assert u(cell.div_late) == sm.div_late
            assert u(cell.wait_index) == sm.wait_index
            assert u(cell.child_blocked) == int(sm.child_blocked)
            assert u(cell.exec_stalled) == int(sm.forced or (m.measured and sm.child_blocked))
            assert bool(u(cell.held_valid) and sm.sticky) == bool(sm.held)
            if sm.held:
                assert (u(cell.held_dir), u(cell.held_set), u(cell.held_data)) == sm.held
            if m.measured:
                count["phase"] += sm.phase
                count["overlap"] += sm.phase and sm.forced
                count["blocked"] += sm.child_blocked and not sm.forced
                count["delay"] += sm.delay != 0 and sm.forced
                count["active"] += sm.forced
        return value

    async def write(addr,data):
        await edge(("w",addr,data))
        if R.is_sequenced(addr):
            await edge()
            await edge()

    for i in range(4):
        await sim.reset()
        await write(R.PIO_COMPAT, 0xff)
        assert sim.model.pio_compat == 0xdf
        await write(R.PAGE_ORDER,i % 2)
        await write(R.IMEM_PTR,1 << (8+i))
        parent = 0x60f0 if i & 1 else 0xa087
        for cmd in (0xc024, parent, 0xbf42, 3):
            await write(R.IMEM_DATA,cmd)   # IRQ WAIT 4, EXEC, delay 31, loop
        put = R.sm_reg(i, R.SM_INSTR)
        await write(R.sm_reg(i, R.SM_TXF), 0x20c5)  # child waits for IRQ5
        await write(put,0x80a0)
        await edge()
        await write(R.CTRL,257 << i)
        await edge()
        await write(R.CTRL,0)
        sm = sim.model.sm[i]
        assert sm.pc == 1 and sm.phase and sm.wait_index == 4
        await write(put,0xa042)
        await edge()
        assert sm.phase
        await write(R.CTRL,257 << i)
        await edge()
        assert sm.phase and sm.pc == 1
        await write(R.IRQ,16)
        await edge()
        assert not sm.phase and sm.pc == 1
        await edge()
        assert sm.exec_valid and not sm.child_blocked
        await edge()
        assert sm.exec_valid and sm.child_blocked and sm.pc == 2
        await edge(("r", R.sm_reg(i,R.SM_EXECCTRL)))
        await write(put,0xa042)
        await edge()
        await edge()
        assert not sm.exec_valid and sm.pc == 3 and sm.delay == 31
        await write(R.CTRL,0)
        saved = sm.delay
        await write(put,0xbf42)
        await edge()
        assert sm.delay == saved

    for seed in range(4):
        await sim.reset()
        stim = Stimulus(701+seed)
        for bus in stim.setup():
            await edge(bus)
        # Cross all four machines with all 256 requested option bytes.
        for slot in range(256):
            i = (slot + seed) % 4
            for t in range(8):
                pins, bus, peek, mid = stim.cycle()
                if t == 0:
                    bus = ("w",R.PIO_COMPAT,slot)
                elif t in (1,2,4,7):
                    word = rng.choice([0xa001,0xa06b,0xa01f,0xa087,0x60f0,0x20c5,0xc024,
                                       0x8080 | rng.randrange(32),0x8000 | rng.randrange(32),
                                       0x80a1,0xa042,0x8000,0x6000,0xc045,rng.randrange(65536)])
                    bus = ("w",R.sm_reg(i,R.SM_INSTR),word)
                elif t==5:
                    bus = ("r",R.sm_reg(i,R.SM_EXECCTRL))
                elif t==3 and slot%3==0:
                    bus = ("w",R.sm_reg(i,R.SM_EXECCTRL),stim.execctrl() | 0x60000 | rng.randrange(32)<<19)
                await edge(bus,pins,peek,mid)
                if t==0 and sim.model.pio_compat == slot & 0xdf:
                    count["configured",slot & 0xdf] += 1
    for item in ("phase","overlap","blocked","delay","active"):
        assert count[item] > 0, item
    seen = sum(bool(count["configured",i]) for i in range(256))
    assert seen == 128, seen
    dut._log.info("E1 %d cycles, %d modes, phase %d, forced over phase %d, blocked child %d, forced over delay %d",
                  sim.cycles,seen,count["phase"],count["overlap"],count["blocked"],count["delay"])
