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
