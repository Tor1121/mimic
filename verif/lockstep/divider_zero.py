"""A clock divider whose whole part is 0 (65,536 clocks), with a fraction.

The RP2040 does not allow that, docs/registers.md does not either, and the
host library refuses it. The random comparison never writes one (stimulus.py)
and the proof for every program leaves it out (verif/formal/program/compare.sv).
Here chip and model are compared through the first long period and what
follows: a carry of the fraction then makes a period of no length, so the
machine ticks again at once.
"""
import cocotb
from cocotb.clock import Clock

from mimic import regs as R
from test_lockstep import Lockstep


@cocotb.test()
async def whole_part_zero(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    ls = Lockstep(dut)
    await ls.reset()

    async def write(reg, value):
        await ls.step(bus=("w", reg, value))
        for _ in range(3):
            await ls.step()

    for sm, frac in enumerate((0, 1, 128, 255)):
        await write(R.IMEM_PTR, (1 << sm) << R.IMEM_PTR_MASK_LSB)
        await write(R.IMEM_DATA, 0xA042)                    # nop
        await write(R.sm_reg(sm, R.SM_CLKDIV), frac << 8)
    ticks = [[] for _ in range(4)]
    await write(R.CTRL, 0xF0F)
    for t in range(66_000):
        before = [sm.pc for sm in ls.model.sm]
        await ls.step()
        for i, sm in enumerate(ls.model.sm):
            if sm.pc != before[i]:
                ticks[i].append(t)
    first = [t[0] for t in ticks]
    assert first == first[:1] * 4 and [len(t) for t in ticks][:3] == [1, 1, 2]
    assert ticks[2][1] == ticks[2][0] + 1 and len(ticks[3]) > 100      # back to back after a carry
