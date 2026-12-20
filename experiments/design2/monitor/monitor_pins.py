"""Let four Modbus lines each fill a queue before the first host read."""
from fractions import Fraction

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer
from cocotb.utils import get_sim_time

from mimic.spi import SpiBus
from mimic.store import StoreHost
from monitors import Monitors
from test_modbus import crc16
import test as chip


PERIOD = 20834
TIMES = [32, 39, 47, 53]


def traffic(channel, count):
    # Each line has its own phase and bit time. Every request is a
    # write to a single register, with one deliberate bit error in
    # the middle six of the first eight. Keep the other requests clean.
    period = PERIOD * TIMES[channel] + [-1324, 3795, -6910, 10023][channel]
    when = 4613 * channel
    events, checks = [], []
    for index in range(count):
        body = bytes([channel + 1, 6, 0, 1, channel, index])
        request = bytearray(body + crc16(body))
        if index in range(1, 7):
            request[index] ^= 1 << channel
        checks.append(int.from_bytes(crc16(request), "little"))
        for byte in request:
            for bit in [0] + [(byte >> k) & 1 for k in range(8)] + [1]:
                events.append((when, channel + 4, bit))
                when += period
        when += period * 40
    return events, checks


@cocotb.test()
async def unserved(dut):
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.uio_in.value = 0xF0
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
    port = await chip.bridge(lambda: Monitors(host, list(zip(range(4, 8), TIMES))))()

    async def drive(streams):
        origin = get_sim_time("ps") + 2_000_000
        wave = 0xF0
        for offset, lane, level in sorted(item for seq in streams for item in seq):
            edge = origin + offset
            if edge % (PERIOD // 2) == 0:
                edge += 1
            dt = edge - get_sim_time("ps")
            if dt:
                await Timer(dt, unit="ps")
            wave = (wave & ~(1 << lane)) | (level << lane)
            dut.uio_in.value = wave
            assert int(dut.uio_oe.value) == 0
        await wait(2300)

    emissions, expected = zip(*(traffic(k, 8) for k in range(4)))
    await drive(emissions)
    assert await chip.bridge(port.poll)() == list(expected)
    assert await chip.bridge(port.poll)() == [[], [], [], []]

    def overrun():
        try:
            port.poll()
        except BufferError:
            return True
        return False

    await drive([traffic(0, 9)[0]])
    assert await chip.bridge(overrun)()
