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


@cocotb.test()
async def spi_reframe(dut):
    """Deselect between SCK edges without waiting for a poll."""
    _, bus, host = await chip.start(dut)

    def setup():
        host.pin_match({2: 1})
        host.match_irq(first=True)
        prog = chip.example("spi_reframe")
        host.load_program(prog, 0)
        cfg = SMConfig.for_program(prog)
        cfg.set_in_pins(0).set_in_shift(False, True, 8).set_jmp_pin(16)
        host.sm_init(0, cfg)
        host.set_enabled(1)

    await chip.bridge(setup)()
    for bits in ("101", "0011100111000011"):
        for bit in bits:
            for sck in (0, 2):
                dut.uio_in.value = int(bit) | sck
                await chip.cycles(dut, 8)
        dut.uio_in.value = 0
        await chip.cycles(dut, 8)
        dut.uio_in.value = 4
        await chip.cycles(dut, 2)

    def check():
        assert not host.rx_empty(0)
        assert host.get(0) == 0x39
        assert not host.rx_empty(0)
        assert host.get(0) == 0xC3
        assert host.rx_empty(0)

    await chip.bridge(check)()
