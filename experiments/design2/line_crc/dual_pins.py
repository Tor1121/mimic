"""Simultaneous Modbus requests on two independent pins. Read results by SPI."""
from fractions import Fraction

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer
from cocotb.utils import get_sim_time

from mimic.spi import SpiBus
from mimic.store import StoreHost
from test_modbus import crc16
from twolines import TwoLines
import test as chip


PERIOD = 20834


def wire(body, step, bad):
    raw = body + crc16(body)
    if bad:
        raw = raw[:-1] + bytes([raw[-1] ^ 2])
    bits = []
    for byte in raw:
        bits.extend([0, *((byte >> bit) & 1 for bit in range(8)), 1])
    return [(i * step, value) for i, value in enumerate(bits)]


@cocotb.test()
async def simultaneous(dut):
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.uio_in.value = 0x30
    spi = chip.SpiMaster(dut)
    spi.half = Fraction(4 * PERIOD, 1000)
    cocotb.start_soon(Clock(dut.clk, PERIOD, unit="ps").start(start_high=False))

    async def wait(n):
        if n:
            await ClockCycles(dut.clk, n)
            await Timer(PERIOD - 5000, unit="ps")

    await wait(8)
    dut.rst_n.value = 1
    await wait(8)
    host = StoreHost(SpiBus(chip.resume(spi.xfer), chip.resume(wait)))
    port = await chip.bridge(lambda: TwoLines(host, chip.EXAMPLES, cycles=417))()
    read = chip.bridge(port.poll)
    first = bytes.fromhex("01 03 00 00 00 02")
    second = bytes.fromhex("11 06 00 01 00 03")

    async def traffic(a, b):
        # Each byte includes the start and stop bits. The two lines
        # run on their own clocks, one faster and one slower than our port.
        left = [(t, 4, v) for t, v in wire(first, 8_773_021, a)]
        right = [(t + 4916, 5, v) for t, v in wire(second, 8_596_153, b)]
        origin = get_sim_time("ps") + 10_000_000
        pins = 0x30
        for offset, lane, value in sorted(left + right):
            target = origin + offset
            if target % (PERIOD // 2) == 0:
                target += 1
            await Timer(target - get_sim_time("ps"), unit="ps")
            pins = (pins & ~(1 << lane)) | (value << lane)
            dut.uio_in.value = pins
            assert int(dut.uio_oe.value) == 0

    for bad_a, bad_b in [(False, False), (True, False), (False, True),
                         (True, True), (False, False)]:
        src = cocotb.start_soon(traffic(bad_a, bad_b))
        got = [], []
        for _ in range(48):
            await wait(600)
            for found, log in zip(await read(), got):
                log.extend(found)
            if got[0] and got[1]:
                break
        assert src.done()
        await src
        assert got == ([(first, not bad_a)], [(second, not bad_b)])
        await wait(4000)
        assert await read() == ([], [])
