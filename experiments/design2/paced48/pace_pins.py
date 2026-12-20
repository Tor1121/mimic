"""Put a maximum ping on one input, read it back and send the reply over SPI."""
from fractions import Fraction

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time

from eth_10base_t import edges, frame
from line48 import sample_frame
from mimic.spi import SpiBus
from mimic.store import StoreHost
from paced import Paced48
from test_eth_ping import PC_IP, PC_MAC, echo_request, eth_ping, sum16
import test as chip


PERIOD = 20834


@cocotb.test()
async def maximum_ping(dut):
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

    def prepare():
        port = Paced48(host, 4, rd=6, examples=chip.EXAMPLES, pulse_ticks=None)
        port.listen()
        return port

    port = await chip.bridge(prepare)()
    request = echo_request(14, size=1472)
    assert len(request) == 1514
    await RisingEdge(dut.clk)
    origin = get_sim_time("ps")
    for ns, level in edges(frame(request), start=503.7, ppm=-100, jitter=6, seed=17):
        offset = round(ns * 1000)
        # Avoid driving and sampling on the same simulator event.
        if offset % (PERIOD // 2) == 0:
            offset += 1
        await Timer(origin + offset - get_sim_time("ps"), unit="ps")
        dut.uio_in.value = level << 6
    await wait(200)
    received, ok = await chip.bridge(port.poll)()
    assert ok and received == request
    reply = eth_ping.answer(received)
    assert len(reply) == 1514

    async def record():
        values = []
        while True:
            await FallingEdge(dut.clk)
            enables = int(dut.uio_oe.value)
            assert enables in (0, 0x30)
            if enables:
                values.append((int(dut.uio_out.value) >> 4) & 3)
            elif values:
                return values

    listener = cocotb.start_soon(record())
    assert await chip.bridge(port.send)(reply) == reply
    await wait(59000)
    assert listener.done()
    wave = await listener
    assert wave[:2] == [0, 0] and wave[2] in (1, 2)
    decoded = sample_frame(wave[1:])
    assert decoded == reply
    assert decoded[:12] == PC_MAC + eth_ping.MAC
    assert decoded[26:34] == eth_ping.IP + PC_IP
    assert sum16(decoded[14:34]) == sum16(decoded[34:]) == 0
    assert decoded[34:36] == bytes(2) and decoded[38:] == request[38:]
    assert await chip.bridge(port.sent)()
