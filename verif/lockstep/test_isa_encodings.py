"""Characterise the raw words in sw/tests/isa_claims.md on both implementations."""

import cocotb

from mimic import regs as R
from test_lockstep import start


async def execute(ls, word, sm=0, setup=None):
    """Fetch one word at PC 0, optionally seeding a register while disabled."""
    await ls.reset()
    await ls.write(R.IMEM_DATA, word)  # reset selects address 0 on all machines
    if setup is not None:
        await ls.write(R.sm_reg(sm, R.SM_INSTR), setup)
    await ls.step()
    await ls.step()  # let the instruction memory write finish
    await ls.write(R.CTRL, 1 << sm)
    await ls.step(peek=R.sm_reg(sm, R.SM_INSTR))
    assert ls.model.last[sm].instr == word
    return ls.model.sm[sm]


@cocotb.test()
async def irq_index_aliases(dut):
    """SM1 distinguishes local absolute (PREV) from local relative (NEXT)."""
    ls = await start(dut)
    for sm in (0, 1):
        for irq, wait, flag in ((0xC008, 0x20C8, 0), (0xC018, 0x20D8, sm)):
            s = await execute(ls, irq, sm)
            assert (s.pc, ls.model.irq) == (1, 1 << flag)

            s = await execute(ls, wait, sm)
            assert (s.pc, ls.model.irq) == (0, 0)
            await ls.write(R.IRQ_FORCE, 1 << flag)
            assert (s.pc, ls.model.irq) == (0, 1 << flag)
            await ls.step()
            assert (s.pc, ls.model.irq) == (1, 0)


@cocotb.test()
async def reserved_in_and_mov(dut):
    """Pin the current effects, including writes of zero visible only in counts."""
    ls = await start(dut)
    s = await execute(ls, 0x4081)  # IN source 4, 1
    assert (s.pc, s.isr, s.isr_cnt) == (1, 0, 1)
    s = await execute(ls, 0x4081, setup=0xA0CB)  # MOV ISR, !NULL
    assert (s.pc, s.isr, s.isr_cnt) == (1, 0x7FFFFFFF, 1)

    s = await execute(ls, 0xA02C)  # MOV X, inverted source 4
    assert (s.pc, s.x) == (1, 0xFFFFFFFF)

    s = await execute(ls, 0xA0FB)  # MOV OSR, operation 3, NULL
    assert (s.pc, s.osr, s.osr_cnt) == (1, 0, 0)
    s = await execute(ls, 0xA0F9, setup=0xE035)  # same operation on X after SET X, 21
    assert (s.pc, s.osr, s.osr_cnt) == (1, 21, 0)
