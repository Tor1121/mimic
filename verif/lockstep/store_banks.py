"""Exercise two banks on consecutive clocks, with simultaneous requests."""
import random

import cocotb

from mimic import regs as R
from test_lockstep import start, u


@cocotb.test()
async def store_banks(dut):
    ls = await start(dut)
    sram = dut.dut.u_store
    rng = random.Random(0x66)
    seen = set()

    async def access(bus=None):
        value = await ls.step(bus=bus, peek=rng.choice((R.STORE_BANK, R.STORE_DATA)))
        assert u(sram.bank) == ls.model.bank
        seen.add(ls.model.bank)
        return value

    for bank in range(16):
        await access(("w", R.STORE_BANK, bank))
        await access(("w", R.STORE_PTR, bank >> 1))
        await access(("w", R.STORE_DATA, 0x1000 + bank))
    assert len(seen) == 16
    # A bank change can straddle a read already issued. After the
    # refill only the new bank's value may appear.
    for i in range(8):
        await access(("w", R.STORE_PTR, i))
        await access(("w", R.STORE_BANK, 0))
        await access()
        assert await access(("r", R.STORE_DATA)) == 0x1000 + 2 * i
    for _ in range(2800):
        address = rng.choice((R.STORE_BANK, R.STORE_BANK, R.STORE_PTR, R.STORE_DATA,
                              R.STREAM_TX, R.STREAM_RX, R.PAGE_LOAD))
        value = rng.getrandbits(4 if address == R.STORE_BANK else 32)
        await access(rng.choice((None, None, ("w", address, value), ("r", address))))
    await ls.reset()
    assert u(sram.bank) == 0
    # Preserve both halves across reset. Use fresh words since the
    # random traffic above may have overwritten any of the rows.
    for bank in (0, 1):
        await access(("w", R.STORE_BANK, bank))
        await access(("w", R.STORE_PTR, 1023))
        await access(("w", R.STORE_DATA, 0x5678 + bank))
    await ls.reset()
    for bank in (0, 1):
        await access(("w", R.STORE_BANK, bank))
        await access(("w", R.STORE_PTR, 1023))
        await access()
        assert await access(("r", R.STORE_DATA)) == 0x5678 + bank
