"""Load and read the target over host SPI. Drive the other bus through four pads."""
from fractions import Fraction

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, Timer

from burst import Burst
from mimic.spi import SpiBus
from mimic.store import StoreHost
import test as chip


PERIOD = 20834


@cocotb.test()
async def exchange(dut):
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.uio_in.value = 4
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
    port = Burst(host)

    def result():
        try:
            return port.poll()
        except BufferError:
            return "overflow"

    def read():
        assert int(dut.uio_oe.value) == 8
        return (int(dut.uio_out.value) >> 3) & 1

    for number, phase in [(160, 200), (155, PERIOD - 200), (161, 5071), (160, 16344)]:
        answer = bytes((19 * k + phase) % 256 for k in range(20))
        request = bytes((255 - 13 * k + number) % 256 for k in range(21))
        await chip.bridge(lambda: port.arm(answer))()
        await wait(12)
        assert int(dut.uio_oe.value) == 0
        await RisingEdge(dut.clk)
        await Timer(phase, unit="ps")
        dut.uio_in.value = 0
        await Timer(12 * PERIOD, unit="ps")
        for pos in range(number):
            bit = (request[pos // 8] >> (7 - pos % 8)) & 1
            dut.uio_in.value = bit
            pause = 13 if pos == 160 else 12 if pos == 31 else 25 if pos == 126 else 0
            await Timer((7 + pause) * PERIOD, unit="ps")
            if pos < 160:
                expected = (answer[pos // 8] >> (7 - pos % 8)) & 1
                assert read() == expected
            await Timer(PERIOD, unit="ps")
            if pos < 160:
                assert read() == expected
            else:
                assert int(dut.uio_oe.value) == 0
            dut.uio_in.value = bit | 2
            await Timer((8 + (21 if pos in [2, 62] else 0)) * PERIOD, unit="ps")
        dut.uio_in.value = 4
        await Timer(32 * PERIOD, unit="ps")
        assert int(dut.uio_oe.value) == 0
        captured = await chip.bridge(result)()
        if number > 160:
            assert captured == "overflow"
        else:
            whole, rest = divmod(number, 8)
            assert captured == (request[:whole], rest, request[whole] >> (8 - rest))
