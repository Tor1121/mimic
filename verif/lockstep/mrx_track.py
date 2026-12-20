"""Follow a free-running 10 Mbit/s signal and compare both halves each cycle."""
import random

import cocotb

from mimic import regs as R
from mimic.peers_eth import Cable
from test_lockstep import start, u


@cocotb.test()
async def clock_tracking(dut):
    ls = await start(dut)
    pad = 6
    coder = (1 << R.CODER_PAIR_EN_LSB) | (1 << R.CODER_MANCH_LSB) | (pad << R.CODER_PAIR_LSB)
    await ls.write(R.MRX_CLOCK, 2)
    await ls.write(R.CODER_CTRL, coder)
    await ls.step()
    await ls.step()
    await ls.write(R.MRX_CLOCK, 1)
    assert await ls.read(R.MRX_CLOCK) == 2

    async def tick(before, after):
        await ls.step(after << pad, mid=before << pad)
        assert u(dut.dut.u_mrx.phase_hi) == ls.model.mrx_phase_hi
        assert u(dut.dut.mrx_clock) == ls.model.mrx_clock

    for error in (-100, 100):
        cable = Cable(sample_ns=500 / 48, seed=500 + error)
        cable.send(bytes(range(24)), gap=1000, jitter=12.5,
                   bit_ns=100 / (1 + error * 1e-6))
        seen = []
        for _ in range(1800):
            await tick(cable.sample(), cable.sample())
            seen += ls.model.mrx_did
        assert seen.count("start") == seen.count("end") == 1
        assert seen.count("bit") == 28 * 8

    rng = random.Random(0x4869)
    for _ in range(1000):
        await tick(rng.randrange(2), rng.randrange(2))
    await ls.write(R.CODER_CTRL, 0)
    await ls.step()
    await ls.step()
    await ls.write(R.MRX_CLOCK, 0)
    await tick(0, 0)
    assert u(dut.dut.u_mrx.phase_hi) == 0
    await ls.reset()
    assert await ls.read(R.MRX_CLOCK) == 0
