"""Use both address replies and check the entire incoming frame and bus history."""
from fractions import Fraction

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer
from cocotb.utils import get_sim_time

from eth_10base_t import edges
from mimic.spi import SpiBus
from mimic.store import StoreHost
from record_bus import check, configure, packet, RD, requests
import test as chip


PERIOD = 20834
assert RD == 6


@cocotb.test()
async def observe(dut):
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.uio_in.value = 128
    spi = chip.SpiMaster(dut)
    spi.half = Fraction(4 * PERIOD, 1000)
    cocotb.start_soon(Clock(dut.clk, PERIOD, unit="ps").start(start_high=False))

    async def wait(count):
        if count:
            await ClockCycles(dut.clk, count)
            await Timer(PERIOD - 5000, unit="ps")

    await wait(8)
    dut.rst_n.value = 1
    await wait(8)
    h = StoreHost(SpiBus(chip.resume(spi.xfer), chip.resume(wait)))

    for joined, count in [(False, 80), (True, 144), (True, 145)]:
        dut.uio_in.value = 128
        log, port = await chip.bridge(configure)(h, joined)
        values = requests(count)
        frame = packet(128)
        changes = {}
        start = get_sim_time("ps")
        for ns, level in edges(frame, start=503.7, ppm=100, jitter=5, seed=18):
            offset = round(ns * 1000)
            if (start + offset) % (PERIOD // 2) == 0:
                offset += 1
            changes.setdefault(offset, {})["wire"] = level << RD
        for i, value in enumerate(values):
            t = (512 + i * 24) * PERIOD + 4108
            changes.setdefault(t, {})["pads"] = value << 2
            changes.setdefault(t + 11 * PERIOD, {})["read"] = value if value in (1, 2) else 0
            changes.setdefault(t + 12 * PERIOD, {})["pads"] = 128
            changes.setdefault(t + 23 * PERIOD, {})["read"] = 0

        wire, pads = 0, 128
        for offset, event in sorted(changes.items()):
            await Timer(start + offset - get_sim_time("ps"), unit="ps")
            wire = event.get("wire", wire)
            pads = event.get("pads", pads)
            dut.uio_in.value = pads | wire
            if "read" in event:
                assert int(dut.uio_oe.value) & 3 == 3
                assert int(dut.uio_out.value) & 3 == event["read"]
        await wait(200)
        await chip.bridge(check)(h, log, port, values, frame)
        await chip.bridge(h.clear)()
