"""SPI master and endpoint on the package. The test never accesses the core."""
from hashlib import sha256

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer
from cocotb.utils import get_sim_time

from experiments.design2.startup.clear import clear_at_power_on
from mimic.spi import SpiBus
from mimic.store import StoreHost
from mimic import regs
import test as chip

PERIOD = 20_834  # ps, 48 MHz rounded to an even period


class BurstHost(StoreHost):
    """Keep chip select low across consecutive instruction or SRAM words."""
    def load_program(self, prog, sm):
        self.bus.write(regs.IMEM_PTR, 1 << (regs.IMEM_PTR_MASK_LSB + sm))
        self.bus.write_stream(regs.IMEM_DATA, getattr(prog, "instructions", prog))

    def store_write(self, addr, words):
        self.bus.write(regs.STORE_PTR, addr)
        self.bus.write_stream(regs.STORE_DATA, words)


async def exchange(dut, tx, clocks=4):
    # SPI mode 0. All host input changes occur on chip falling edges.
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0
    out = bytearray()
    half = clocks * PERIOD
    await Timer(half, unit="ps")
    for byte in tx:
        result = 0
        for bit in reversed(range(8)):
            value = ((byte >> bit) & 1) << 2
            dut.ui_in.value = value
            await Timer(half, unit="ps")
            dut.ui_in.value = value | 2
            if clocks == 4:
                result = (result << 1) | ((int(dut.uo_out.value) >> 3) & 1)
            await Timer(half, unit="ps")
            dut.ui_in.value = value
        out.append(result)
    await Timer(half, unit="ps")
    dut.ui_in.value = 1
    await Timer(2 * half, unit="ps")
    return bytes(out)


async def load(dut, configure):
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 1
    dut.uio_in.value = 8
    cocotb.start_soon(Clock(dut.clk, PERIOD, unit="ps").start(start_high=False))
    await ClockCycles(dut.clk, 12)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 12)
    send = chip.resume(exchange)
    wait = chip.resume(chip.cycles)
    bus = SpiBus(lambda data: send(dut, data), lambda n: wait(dut, n))
    # A 12 MHz write clock needs the SPI input filter switched off.
    # Keep reads at 6 MHz, including the filter readback.
    await chip.bridge(bus.write)(regs.SYSCFG, 1 << regs.SYSCFG_HOSTFILT_OFF_LSB)
    assert await chip.bridge(bus.read)(regs.SYSCFG) == 1 << regs.SYSCFG_HOSTFILT_OFF_LSB
    bus.xfer_write = lambda data: send(dut, data, 2)
    host = BurstHost(bus)
    await chip.bridge(clear_at_power_on)(host)
    dut._log.info("Cold start complete. Loading programs and preamble.")
    # cocotb uses the callback's __qualname__ for the bridge thread.
    # A partial or a callable instance need not have that attribute.
    def install():
        configure(host)

    await chip.bridge(install)()
    dut._log.info("Armed. No SPI during the test interval.")
    return host


async def drive(dut, line, amount):
    trace = bytearray()
    assert amount > 0
    for i in range(amount):
        await FallingEdge(dut.clk)
        if i == 0:
            first = get_sim_time("ps")
        assert int(dut.ui_in.value) == 1
        # MISO reports the top FIFO status bit even with CS high.
        assert int(dut.uo_out.value) & ~8 == 0
        oe, out = int(dut.uio_oe.value), int(dut.uio_out.value)
        pads = line.sample(oe, out)
        dut.uio_in.value = pads
        trace.extend((pads, oe, out))
    assert get_sim_time("ps") - first == (amount - 1) * PERIOD
    return sha256(trace).hexdigest()
