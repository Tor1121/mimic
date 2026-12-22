"""Run with COCOTB_TEST_MODULES=no_host and the paths in docs/no-host.md."""
import os
from unittest.mock import patch

import cocotb
from cocotb.triggers import FallingEdge, Timer

import test as chip
from bench import Bench


async def pins(dut, bench):
    while True:
        await FallingEdge(dut.clk)
        await Timer(1, unit="ns")
        spi = (int(dut.ui_in.value) & 7) | (int(dut.uo_out.value[3]) << 3)
        dut.uio_in.value = bench.sample(int(dut.uio_out.value), int(dut.uio_oe.value), spi)


async def exercise(dut, kind):
    bench = Bench(kind)
    with patch.object(chip, "CLK_NS", 25):
        _, bus, host = await chip.start(dut)
        monitor = cocotb.start_soon(pins(dut, bench))
        try:
            await chip.bridge(bench.run)(host, bus.idle)
        finally:
            monitor.cancel()
    bench.save(os.environ.get("TRACE_DIR", "traces"))


@cocotb.test()
async def address_answer(dut):
    await exercise(dut, "ethernet")


@cocotb.test()
async def watch_and_replace(dut):
    await exercise(dut, "i2c")
