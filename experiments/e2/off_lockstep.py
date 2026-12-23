# SPDX-License-Identifier: Apache-2.0
"""Compare E2 RTL with the original E1 lockstep model in the off domain."""
import cocotb
from stimulus import Stimulus
from test_lockstep import start, u


@cocotb.test()
async def route_off(dut):
    ls = await start(dut)
    masked = total = 0
    for seed in range(1, 21):
        await ls.reset()
        stim = Stimulus(seed)
        for op in stim.setup():
            await ls.step(0, op)
            assert u(dut.dut.crc_route) == 0
            total += 1
        for _ in range(4000):
            pads, bus, peek, mid = stim.cycle()
            if bus and bus[:2] == ("w", 0x63) and bus[2] & 15:
                masked += 1
                dut._log.info("seed %d clock %d route write %#x", seed, ls.cycles, bus[2])
                bus = ("w", 0x63, bus[2] & ~15)
            await ls.step(pads, bus, peek, mid)
            assert u(dut.dut.crc_route) == 0
            total += 1
        for addr in (0x63, 0x64):
            await ls.step(0, ("r", addr))
            total += 1
        ls.cycles = 0
    assert masked > 0
    dut._log.info("%d clocks, %d route writes held off", total, masked)
