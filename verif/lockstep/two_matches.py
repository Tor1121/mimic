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
