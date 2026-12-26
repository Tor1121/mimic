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


@cocotb.test()
async def each_user_in_its_own_half(dut):
    """Machine traffic with every value of STORE_BANK, the two halves holding
    different words. One machine asks for words and writes words at addresses
    (STREAM_RX), a stream out feeds the same machine (STREAM_TX), pages are
    loaded into another machine, and the host reads and writes. Model and
    Verilog are compared after every clock, both halves are read back at the
    end. A fault that sent the look-ups and writes to the half of the stream
    out went unnoticed before this test: no other one runs a machine's
    traffic with the two in different halves."""
    from collections import Counter
    from mimic.asm import assemble_one
    from mimic.host import SMConfig
    ls = await start(dut)
    rng = random.Random(0x384)
    seen = Counter()

    async def write(addr, data):
        await ls.step(rng.getrandbits(16), ("w", addr, data))
        for _ in range(2):
            await ls.step(rng.getrandbits(16))

    for half in (0, 1):
        await write(R.STORE_BANK, half)
        await write(R.STORE_PTR, 0)
        for i in range(1024):
            await ls.step(0, ("w", R.STORE_DATA, (0xA5A5 if half else 0) ^ (i * 40503 & 0xFFFF)))
            await ls.step(0)

    ram = assemble_one(".program ram\n in pins, 16\n in pins, 11\n push block\n pull noblock\n mov pins, osr\n")
    c = SMConfig.for_program(ram)
    c.set_in_pins(0).set_out_pins(8, 8).set_in_shift(False, False, 32).set_wrap(0, 4)
    stream = (1 << 31) | (2 << 28)
    ask = stream | (1 << R.STREAM_LOOK_LSB) | (1 << R.STREAM_WRITES_LSB)
    for bank in range(16):
        await ls.reset()                                        # every user idle, both halves keep their words
        await write(R.STORE_BANK, bank)
        assert ls.model.bank == bank
        await write(R.IMEM_PTR, 1 << (R.IMEM_PTR_MASK_LSB + 2))
        for word in ram.instructions:
            await write(R.IMEM_DATA, word)
        for off, val in ((R.SM_CLKDIV, c.clkdiv), (R.SM_EXECCTRL, c.execctrl), (R.SM_SHIFTCTRL, c.shiftctrl),
                         (R.SM_PINCTRL, c.pinctrl), (R.SM_EXTCTRL, c.extctrl)):
            await write(R.sm_reg(2, off), val)
        await write(R.sm_reg(2, R.SM_INSTR), 0)
        await write(R.STREAM_RX, ask)
        await write(R.CTRL, 0b0100)
        for i in range(600):
            bus = None
            if i % 40 == 5:
                first = rng.randrange(1000)
                bus = ("w", R.STREAM_TX, first | (first + 5) << 16 | stream)
            elif i % 150 == 20:
                bus = ("w", R.PAGE_LOAD, rng.randrange(32) | 1 << 8)
            elif i % 7 == 3:
                bus = rng.choice((("r", R.STORE_DATA), ("w", R.STORE_DATA, rng.getrandbits(16)),
                                  ("w", R.STORE_PTR, rng.randrange(1024))))
            await ls.step(rng.getrandbits(16), bus)
            for what in ls.model.did:
                seen[what, bank >> 2 & 1, bank >> 1 & 1] += 1
    for reg in (R.CTRL, R.STREAM_RX, R.STREAM_TX):
        await write(reg, 0)
    for _ in range(80):
        await ls.step(0)
    for half in (0, 1):
        await write(R.STORE_BANK, half)
        await write(R.STORE_PTR, 0)
        for _ in range(1024):
            await ls.step(0, ("r", R.STORE_DATA))
            await ls.step(0)
    for what in ("macro: look", "macro: write at an address"):
        for halves in ((0, 0), (0, 1), (1, 0), (1, 1)):
            assert seen[(what, *halves)] > 20, (what, halves, seen)
    dut._log.info("two halves: %s" % dict(sorted(seen.items())))
