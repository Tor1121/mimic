"""Compare both samples, window state, frame edges and clock writes."""
import random

import cocotb

from mimic import regs as R
from mimic.peers_eth import Cable
from test_lockstep import start, u


@cocotb.test()
async def both_clocks(dut):
    ls = await start(dut)
    pad = 6
    coder = (1 << R.CODER_PAIR_EN_LSB) | (1 << R.CODER_MANCH_LSB) | (pad << R.CODER_PAIR_LSB)
    assert await ls.read(R.MRX_CLOCK) == 0
    for fast in (1, 0, 1):
        await ls.write(R.MRX_CLOCK, 0xFFFFFFFE | fast)
        assert await ls.read(R.MRX_CLOCK) == fast
        await ls.write(R.CODER_CTRL, coder)
        await ls.step()
        await ls.step()
        await ls.write(R.MRX_CLOCK, 1 - fast)
        assert await ls.read(R.MRX_CLOCK) == fast
        wire = Cable(sample_ns=500 / (40 + 8 * fast))
        wire.send(bytes(range(16)), gap=500, jitter=3.5)
        seen = []
        for _ in range(1500):
            mid = wire.sample() << pad
            await ls.step(wire.sample() << pad, peek=R.MRX_CLOCK, mid=mid)
            seen += ls.model.mrx_did
            assert u(dut.dut.mrx_clock) == fast
        assert seen.count("start") == seen.count("end") == 1
        assert seen.count("bit") == (16 + 4) * 8
        await ls.write(R.CODER_CTRL, 0)
        await ls.step()
        await ls.step()

    # Arbitrary edges also exercise invalid delimiters and loss of sync.
    rng = random.Random(0x69)
    await ls.write(R.CODER_CTRL, coder)
    for _ in range(2000):
        await ls.step(rng.getrandbits(16), mid=rng.getrandbits(16))
    await ls.reset()
    assert await ls.read(R.MRX_CLOCK) == 0
