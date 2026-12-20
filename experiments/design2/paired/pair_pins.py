"""Send the last ping reply on two pins as the next full-size ping arrives."""
from fractions import Fraction

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer
from cocotb.utils import get_sim_time

from eth_10base_t import edges, frame
from line48 import sample_frame
from mimic.spi import SpiBus
from mimic.store import StoreHost
from pair48 import Pair48
from test_eth_ping import echo_request, eth_ping, sum16
import test as chip


PERIOD = 20834


@cocotb.test()
async def two_full_frames(dut):
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.uio_in.value = 0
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
    assert not spi._lead()
    host = StoreHost(SpiBus(chip.resume(spi.xfer), chip.resume(wait)))
    reply = eth_ping.answer(echo_request(11, size=1472))
    request = echo_request(12, size=1472)
    assert len(request) == len(reply) == 1514
    pair = await chip.bridge(lambda: Pair48(host, reply, examples=chip.EXAMPLES))()

    async def record():
        levels = []
        for _ in range(60000):
            await FallingEdge(dut.clk)
            enabled = int(dut.uio_oe.value)
            assert enabled in (0, 0x30)
            if enabled:
                levels.append((int(dut.uio_out.value) >> 4) & 3)
            elif levels:
                return levels
        raise AssertionError("The reply did not finish")

    async def receive():
        # Wait for the output pair to turn on. Send an unrelated request
        # immediately so almost the entire frame overlaps the reply.
        for _ in range(500):
            await FallingEdge(dut.clk)
            if int(dut.uio_oe.value) == 0x30:
                break
        else:
            raise AssertionError("No reply on the two output pins")
        origin = get_sim_time("ps")
        overlap = 0
        for ns, level in edges(frame(request), start=53.7, ppm=100, jitter=5, seed=9):
            offset = round(ns * 1000)
            if offset % (PERIOD // 2) == 0:
                offset += 1
            await Timer(origin + offset - get_sim_time("ps"), unit="ps")
            dut.uio_in.value = level << 6
            if int(dut.uio_oe.value) == 0x30:
                overlap = offset
        assert overlap >= 1_220_000_000  # at least 1.220 ms
        return overlap

    listener = cocotb.start_soon(record())
    source = cocotb.start_soon(receive())
    await chip.bridge(pair.start)()
    assert await chip.bridge(pair.poll)() is None
    await wait(59000)
    assert listener.done() and source.done()
    wave = await listener
    overlap = await source
    assert wave[:2] == [0, 0] and wave[2] in (1, 2)
    decoded = sample_frame(wave[1:])
    assert decoded == reply
    received, good = await chip.bridge(pair.poll)()
    assert good and received == request
    for data in (decoded, received):
        assert sum16(data[14:34]) == sum16(data[34:]) == 0
    dut._log.info("Overlap through %d ps, %d clocks of output", overlap, len(wave))
