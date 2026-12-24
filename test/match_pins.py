# SPDX-License-Identifier: Apache-2.0
"""Decode two strobed addresses on one set of package pins."""
import cocotb

import test as chip
from mimic import regs as R
from mimic.host import SMConfig


@cocotb.test()
async def shared_address(dut):
    _, _, host = await chip.start(dut)
    addresses = (3, 12)
    prog = chip.example("address_match")
    dut.uio_in.value = 4

    def setup():
        for i, addr in enumerate(addresses):
            levels = {4 + bit: addr >> bit & 1 for bit in range(4)}
            levels[2] = 0
            host.pin_match(levels, second=bool(i))
            host.load_program(prog, i)
            cfg = SMConfig.for_program(prog)
            cfg.set_in_pins((R.VPIN_MATCH, R.VPIN_MATCH_B)[i]).set_set_pins(i, 1)
            host.sm_init(i, cfg)
            host.sm_set_pindirs(i, 1 << i, 1 << i)
        host.enable_in_sync(3)

    await chip.bridge(setup)()
    for addr in range(16):
        for cs in (1, 0):
            dut.uio_in.value = (addr << 4) | (cs << 2)
            await chip.cycles(dut, 10)
            assert int(dut.uio_oe.value) == 3
            answer = sum(1 << i for i, pattern in enumerate(addresses) if pattern == addr)
            assert int(dut.uio_out.value) & 3 == (0 if cs else answer)
