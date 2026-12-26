"""Exercise both masks, sequenced writes and the delayed comparison results."""
import random

import cocotb

from mimic import regs as R
from test_lockstep import start, u


@cocotb.test()
async def two_matches(dut):
    ls = await start(dut)
    rng = random.Random(0x67)
    seen = set()
    for i in range(3000):
        pad = rng.getrandbits(16)
        bus = None
        if i % 13 in (0, 1, 4, 8):
            addr = rng.choice((R.PIN_MATCH, R.PIN_MATCH_B, R.INPUT_SYNC_BYPASS, R.PAD_IN_INV))
            value = rng.getrandbits(16) | (1 << (16 + rng.randrange(16)))
            bus = ("w", addr, value)
        await ls.step(pad, bus, peek=rng.choice((R.PINS, R.PIN_MATCH, R.PIN_MATCH_B)))
        assert u(dut.dut.pin_match_b) == ls.model.pin_match_b
        assert u(dut.dut.match_b_q) == ls.model.match_b_q
        seen.add((ls.model.match_q, ls.model.match_b_q))
    assert len(seen) == 4
    await ls.reset()
    assert not u(dut.dut.pin_match_b) and not u(dut.dut.match_b_q)


@cocotb.test()
async def match_irq(dut):
    """Both patterns can set even when the host clears on that edge."""
    ls = await start(dut)
    assert await ls.step(bus=("r", R.MATCH_IRQ)) == 0
    for reg, value in ((R.INPUT_SYNC_BYPASS, 3), (R.PIN_MATCH, 0x10001),
                       (R.PIN_MATCH_B, 0x20002), (R.INTE, 0x300)):
        await ls.step(bus=("w", reg, value))
        await ls.step()
        await ls.step()
    for mask in range(4):
        await ls.step(bus=("w", R.MATCH_IRQ, mask))
        await ls.step(3, ("w", R.IRQ, 3))
        assert await ls.step(3, ("r", R.IRQ)) == mask
        await ls.step(3, ("w", R.IRQ, 3))
        assert await ls.step(3, ("r", R.IRQ)) == 0
        await ls.step()
    rng = random.Random(0x6C)
    for _ in range(2000):
        reg = rng.choice((R.MATCH_IRQ, R.IRQ, R.IRQ_FORCE, R.IRQ, R.PINS))
        data = rng.randrange(8)
        bus = None if reg == R.PINS else ("w", reg, data)
        await ls.step(rng.randrange(4), bus, peek=R.PINS)
        assert u(dut.dut.match_irq) == ls.model.match_irq
    await ls.step(bus=("w", R.MATCH_IRQ, 3))
    await ls.reset()
    assert await ls.step(bus=("r", R.MATCH_IRQ)) == 0
