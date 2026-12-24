# SPDX-License-Identifier: Apache-2.0
"""Check actual pending pages, holds and live changes against the independent model."""
import random

import cocotb
from mimic import regs as R
from test_lockstep import start, u


@cocotb.test()
async def rotating_priority(dut):
    ls = await start(dut)
    m = ls.model
    rng = random.Random(0xFA17)

    async def clock(bus=None):
        v = await ls.step(bus=bus, peek=R.PAGE_ORDER)
        assert u(dut.dut.u_store.fair_pages) == m.fair_pages
        if bus and bus[0] == "r" and bus[1] == R.PAGE_ORDER:
            assert v == m.fair_pages
        return v

    async def load(addr, word):
        await clock(("w", addr, word))
        for _ in range(3):
            await clock()

    # Request page zero in a loop. Ignore exactly one load if the host
    # overwrites its pending page number, according to the original contract.
    for fair in (False, True):
        await ls.reset()
        assert await clock(("r", R.PAGE_ORDER)) == 0
        await clock(("w", R.PAGE_ORDER, 0xfffffffe | fair))
        assert await clock(("r", R.PAGE_ORDER)) == fair
        await load(R.STORE_PTR, 0)
        for i in range(32):
            await clock(("w", R.STORE_DATA, 0 if i else 0xe000))
            await clock()
        await load(R.IMEM_DATA, 0xe000)
        for i in range(4):
            await load(R.sm_reg(i, R.SM_PINCTRL), (5 << 26) | (27 << 5))
            await load(R.sm_reg(i, R.SM_EXTCTRL), 1 << R.EXTCTRL_PAGES_LSB)
        await clock(("w", R.CTRL, 15))
        await clock()
        assert m.hold == 15
        observed = []
        for t in range(1190):
            if m.pg_jump:
                observed.append((t+1, m.pg_sm))
            await clock()
        assert observed == [(99*(i+1), i % (4 if fair else 2)) for i in range(12)], observed

    # Exact tie on the owner's last edge. The previous policy decides the grant.
    for k in range(1250):
        busy, owner, jump, before = m.pg_busy, m.pg_sm, m.pg_jump, m.fair_pages
        pending = m.pend[:]
        if jump:
            request = ("w", R.PAGE_ORDER, int(not before))
        elif k % 7 == 0:
            request = ("w", R.PAGE_LOAD, rng.randrange(4) << 8)
        elif k % 29 == 0:
            request = ("w", R.sm_reg(3, R.SM_CLKDIV), 1 << 16)
        else:
            request = None
        await clock(request)
        if busy and jump:
            assert sum(pending) >= 3
            first = (owner+1)%4 if before else 0
            expected = next((first+i)%4 for i in range(4) if pending[(first+i)%4])
            assert m.pg_sm == expected and m.fair_pages != before
    await ls.reset()
    assert await clock(("r", R.PAGE_ORDER)) == 0
