# SPDX-License-Identifier: Apache-2.0
"""Six traces through real chip pins, one reset, one load, continuous clock."""
from fractions import Fraction
import json
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer
from cocotb.utils import get_sim_time

from experiments.design2.startup.clear import clear_at_power_on
from mimic import regs
from mimic.spi import SpiBus
from fast_spi import Streams, accelerate
from mimic.store import StoreHost
import test as chip

from traffic import DP, HALF, MODES, PERIOD, RD, Case, Traffic, compare


async def _drive(dut, traffic):
    """Independent async Manchester edges and a four-clock USB peer."""
    level = 0
    direct = 1 << DP
    await FallingEdge(dut.clk)
    origin = get_sim_time("ps")

    async def incoming():
        nonlocal level
        for offset, value in traffic.events:
            await Timer(origin + offset - get_sim_time("ps"), unit="ps")
            level = value
            dut.uio_in.value = direct | (level << RD)

    source = cocotb.start_soon(incoming())
    for _ in range(traffic.cycles):
        assert int(dut.ui_in.value) & 1, "SPI active in timed interval"
        direct = traffic.pads(int(dut.uio_out.value), int(dut.uio_oe.value))
        dut.uio_in.value = direct | (level << RD)
        await FallingEdge(dut.clk)
    assert source.done() and level == 0
    await source
    assert int(dut.uio_oe.value) == 0
    assert get_sim_time("ps") - origin == traffic.cycles * PERIOD
    dut.uio_in.value = 1 << DP
    await Timer(HALF - 5000, unit="ps")


async def start_dut(dut):
    spi = chip.SpiMaster(dut)
    spi.half = Fraction(4*PERIOD, 1000)

    async def wait(n):
        if n:
            await ClockCycles(dut.clk, n)
            await Timer(PERIOD - 5000, unit="ps")

    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.uio_in.value = 1 << DP
    cocotb.start_soon(Clock(dut.clk, PERIOD, unit="ps").start(start_high=False))
    await wait(8)
    dut.rst_n.value = 1
    await wait(8)
    assert not spi._lead()
    bus = SpiBus(chip.resume(spi.xfer), chip.resume(wait))
    fast = os.environ.get("OVERLAP_FAST") == "1"
    host = Streams(bus) if fast else StoreHost(bus)
    if fast:
        await chip.bridge(accelerate)(host)

        async def write(tx):
            # Keep CTRL transfers and all reads at the original rate,
            # including the final divider restart before each trace.
            if tx[0] & 0x7f == regs.CTRL:
                return await spi.xfer(tx)
            spi.half = Fraction(2*PERIOD, 1000)
            try:
                return await spi.xfer(tx)
            finally:
                spi.half = Fraction(4*PERIOD, 1000)

        bus.xfer_write = chip.resume(write)
    dut._log.info("SPI setup, fast writes %s", fast)
    # Own the entire memory on this cold start. Write it before any
    # host pointer access can issue a speculative read.
    await chip.bridge(clear_at_power_on)(host)
    dut._log.info("Cleared cold SRAM")
    return host, wait


@cocotb.test()
async def overlapping_links(dut):
    host, wait = await start_dut(dut)
    case = Case()
    group = {}
    links = None
    for mode in MODES:
        traffic = Traffic(mode, case)
        if links is None:
            links = await chip.bridge(traffic.load)(host)
        else:
            await chip.bridge(links.rearm)(case.payload, case.toggle)
        await wait(24)
        dut._log.info("Starting %s", mode)
        await _drive(dut, traffic)
        group[mode] = await chip.bridge(traffic.check)(links)
        dut._log.info("OVERLAP %s", json.dumps(group[mode].record(), sort_keys=True))
    compare(group)
    dut._log.info("PASS six modes with one SPI program load and one reset")
