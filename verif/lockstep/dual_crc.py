"""Check the second accumulator on every clock, including handovers."""
import random

import cocotb

from mimic import regs as R
from test_lockstep import start, u


@cocotb.test()
async def concurrent_checksums(dut):
    ls = await start(dut)
    rng = random.Random(63)
    unit = dut.dut.u_aux_crc

    async def cycle(bus=None):
        await ls.step(rng.getrandbits(16), bus, peek=rng.choice((R.CRC_ROUTE, R.CRC_AUX)))
        ref = ls.model.aux
        assert u(dut.dut.crc_route) == ls.model.crc_route
        assert (u(unit.crc), u(unit.owner), u(unit.vpin), u(unit.was_en)) == (
            ref.crc_reg, ref.crc_owner, ref.vpin_out, ref.crc_was_en)
        assert (u(unit.ok), u(unit.send_bit)) == (ref.crc_ok, ref.crc_send_bit)

    async def write(address, data):
        await cycle(("w", address, data))
        if R.is_sequenced(address):
            await cycle()
            await cycle()

    for sm in range(4):
        await write(R.sm_reg(sm, R.SM_PINCTRL), 24 << R.PINCTRL_SET_BASE_LSB | 3 << R.PINCTRL_SET_COUNT_LSB)
        await write(R.sm_reg(sm, R.SM_EXTCTRL), 1 << R.EXTCTRL_CRC_LSB)

    for mask in range(16):
        await write(R.CRC_ROUTE, mask)
        assert ls.model.crc_route == mask
        for reg in (R.CRC_POLY_A, R.CRC_POLY_B, R.CRC_RES_A, R.CRC_RES_B,
                    R.CRC_INIT_A, R.CRC_INIT_B, R.CRC_CTRL):
            await write(reg, rng.getrandbits(32))
        await write(R.sm_reg(0, R.SM_INSTR), 0xE001)
        await write(R.CRC_ROUTE, 15 ^ mask)  # same clock as the EN command
        assert ls.model.crc_route == mask
        for sm in range(1, 4):
            await write(R.sm_reg(sm, R.SM_INSTR), 0xE005)
        for _ in range(180):
            sm = rng.randrange(4)
            op = rng.choice([0x4001, 0x4001, 0x6001, 0xE001, 0xE005, 0xE003, 0xE007])
            await write(R.sm_reg(sm, R.SM_INSTR), op)
        for sm in range(4):
            await write(R.sm_reg(sm, R.SM_INSTR), 0xE000)
        await cycle()
    await ls.reset()
    await cycle()
    assert not ls.model.crc_route and not ls.model.aux.crc_reg


@cocotb.test()
async def result_before_the_first_bit(dut):
    """CRC_OK in the clock in which a unit is switched on, for start values of
    all ones: 1 exactly when the residue is the ones of the polynomial's
    width. The Verilog works that out without building the start value, and a
    fault there went unnoticed before this test."""
    ls = await start(dut)
    seen = {0: 0, 1: 0}

    async def write(address, data):
        await ls.write(address, data)
        for _ in range(3):
            await ls.step(peek=R.CRC_REG)

    await write(R.sm_reg(0, R.SM_PINCTRL), 24 << R.PINCTRL_SET_BASE_LSB | 3 << R.PINCTRL_SET_COUNT_LSB)
    await write(R.sm_reg(0, R.SM_EXTCTRL), 1 << R.EXTCTRL_CRC_LSB)
    await write(R.CRC_CTRL, 1)                                       # INIT_ONES
    for width in (1, 5, 8, 16, 31, 32):
        ones = (0xFFFFFFFF << (32 - width)) & 0xFFFFFFFF
        await write(R.CRC_POLY_A, 1 << (32 - width) | (0x80000000 if width > 1 else 0))
        for residue in (ones, 0, ones ^ 0x80000000, ones ^ 1 << (32 - width)):
            await write(R.CRC_RES_A, residue)
            for route in (0, 1):                                     # each of the two units
                await write(R.CRC_ROUTE, route)
                await ls.write(R.sm_reg(0, R.SM_INSTR), 0xE001)      # switched on
                for _ in range(4):
                    await ls.step(peek=R.PINS)
                    unit = ls.model.aux if route else ls.model
                    if unit.crc_en:
                        rtl = dut.dut.u_aux_crc if route else dut.dut.u_crc
                        assert u(rtl.ok) == unit.crc_ok == int(residue == ones), (width, hex(residue), route)
                        seen[unit.crc_ok] += 1
                await write(R.sm_reg(0, R.SM_INSTR), 0xE000)
    assert min(seen.values()) >= 12, seen
