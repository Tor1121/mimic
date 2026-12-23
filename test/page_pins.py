# SPDX-License-Identifier: Apache-2.0
"""A visible page completion on each of uo_out[7:4]. SPI setup, then silence."""
import cocotb

import test as chip
from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.store import StoreHost

ASK = assemble_one(".program ask\n set pins, 0\n")
SHOW = assemble_one(".program show\n mov pins, !null\n mov pins, null\n set pins, 0\n")


def install(host, mode, mask=15):
    assert host.bus.read(R.PAGE_ORDER) == 0
    host.page_fair(mode)
    assert host.bus.read(R.PAGE_ORDER) == int(mode)
    host.store_page(0, SHOW)
    host.load_program(ASK)
    for sm in range(4):
        c = SMConfig.for_program(ASK)
        c.set_out_pins(12+sm, 1).set_set_pins(27, 5).set_wrap(0, 31)
        c._field("extctrl", R.EXTCTRL_PAGES_LSB, 1, 1)
        host.sm_init(sm, c)
    host.set_enabled(mask)


def pulses(lines, mode):
    assert len(set(map(len, lines))) == 1
    edges = sorted((t, n) for n, line in enumerate(lines) for t, high in enumerate(line) if high)
    assert len(edges) >= 12, edges
    assert edges == [(edges[0][0]+99*i, i % (4 if mode else 2)) for i in range(len(edges))], edges
    return edges


async def run(dut, fair):
    _, bus, _ = await chip.start(dut)
    lines = [[] for _ in range(4)]
    for i, line in enumerate(lines):
        cocotb.start_soon(chip.record(dut, i+4, line))

    def drive():
        install(StoreHost(bus), fair)
        bus.idle(1200)

    await chip.bridge(drive)()
    dut._log.info("fair=%d release pulses %s", fair, pulses(lines, fair))


@cocotb.test()
async def priority_through_spi(dut):
    await run(dut, False)


@cocotb.test()
async def fair_through_spi(dut):
    await run(dut, True)
