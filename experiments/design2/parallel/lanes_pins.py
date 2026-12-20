"""Look at all 15 available outputs while the host reads the ID through SPI."""
from fractions import Fraction

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer

from lanes import ParallelTx
from mimic import regs
from mimic.spi import SpiBus
from mimic.store import StoreHost
import test as chip


PERIOD = 20834


@cocotb.test()
async def wires(dut):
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
    host = StoreHost(SpiBus(chip.resume(spi.xfer), chip.resume(wait)))

    async def transfer(data, bit, address):
        port = await chip.bridge(lambda: ParallelTx(host, count=len(data), cycles=bit))()
        pins = port.pins
        assert 11 not in pins
        mask = sum(1 << k for k in pins)
        length = len(data[0])
        running = cocotb.triggers.Event()

        async def listen():
            traces = [[1] for _ in pins]
            active = False
            for _ in range(50000):
                await FallingEdge(dut.clk)
                assert int(dut.uio_oe.value) == mask & 255
                value = int(dut.uio_out.value) | (int(dut.uo_out.value) << 8)
                if not active:
                    if value & mask == mask:
                        continue
                    assert value & mask == 0
                    active = True
                    running.set()
                for k, trace in zip(pins, traces):
                    trace.append((value >> k) & 1)
                if len(traces[0]) > bit * (length * 10 + 1):
                    return traces
            raise AssertionError("Missing UART start or stop")

        receiver = cocotb.start_soon(listen())
        await chip.bridge(lambda: port.send(data, address=address))()
        if len(data) == 15:
            await running.wait()
            assert await chip.bridge(lambda: host.bus.read(regs.ID))() == 0x4D494D43
            assert not receiver.done()
        waves = await receiver
        for payload, trace in zip(data, waves):
            assert chip.decode_uart(trace, bit) == list(payload)
            expected = [1]
            for byte in payload:
                levels = [0] + [(byte >> k) & 1 for k in range(8)] + [1]
                expected.extend(v for v in levels for _ in range(bit))
            assert trace == expected + [1] * bit
        assert await chip.bridge(port.done)()

    await transfer([bytes([0x55 ^ (1 << k), 0xF0 + k]) for k in range(5)], 16, None)
    await transfer([bytes([k * 17, 255 - k * 17, 0, k, 255]) for k in range(15)], 17, 80)
