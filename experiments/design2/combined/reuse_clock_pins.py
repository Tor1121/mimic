"""Use a single clock for two digital protocols and change roles over SPI."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer
from cocotb.utils import get_sim_time

from eth_10base_t import edges
from long_frame import RD, listen
from mimic.spi import SpiBus
from mimic.store import StoreHost
from reuse_clock import DP, PAIR, finished, packet, prepare_usb, usb_sample
import test as chip


@cocotb.test()
async def change_protocols(dut):
    # Nearest even picosecond to 1/48 MHz. Only the initial six clocks reset.
    spi = chip.SpiMaster(dut, clk_per_half=5)
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.uio_in.value = 1 << DP
    cocotb.start_soon(Clock(dut.clk, 20834, unit="ps").start())
    await ClockCycles(dut.clk, 6)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 6)
    wait = chip.resume(chip.cycles)
    host = StoreHost(SpiBus(chip.resume(spi.xfer), lambda n: wait(dut, n)))

    async def release():
        await chip.bridge(host.clear)()
        await FallingEdge(dut.clk)
        assert int(dut.uio_oe.value) == 0

    async def usb(address):
        dut.uio_in.value = 1 << DP
        peer = await chip.bridge(prepare_usb)(host, address)
        for _ in range(4096):
            await FallingEdge(dut.clk)
            dut.uio_in.value = usb_sample(peer, int(dut.uio_oe.value), int(dut.uio_out.value))
            if peer.done:
                break
        finished(peer)
        assert int(dut.uio_oe.value) & PAIR == 0
        await release()

    await usb(11)
    dut.uio_in.value = 0
    port = await chip.bridge(listen)(host)
    raw = packet(65)
    start = get_sim_time("ps")
    for ns, level in edges(raw, start=503.7, ppm=100, jitter=12.5, seed=65):
        await Timer(start + round(ns * 1000) - get_sim_time("ps"), unit="ps")
        assert int(dut.uio_oe.value) & (1 << RD) == 0
        dut.uio_in.value = level << RD
    await ClockCycles(dut.clk, 200)
    assert await chip.bridge(port.poll_raw)() == (raw, True)
    await release()
    await usb(42)
