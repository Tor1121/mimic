"""Drive the two-feature design at 20,834 ps with and without routed delays."""
from fractions import Fraction

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time

import test as chip
from mimic.spi import SpiBus
from mimic.store import StoreHost
from reuse_clock import DP, PAIR, finished, packet, prepare_usb, usb_sample
from workload import HALF_PS, INACTIVE, configure, stimulus

PERIOD = 2 * HALF_PS
LEAD = 5000


@cocotb.test()
async def change_bus(dut):
    # Start with all inputs stable before the first rising clock.
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.uio_in.value = 1 << DP
    spi = chip.SpiMaster(dut)
    spi.half = Fraction(4 * PERIOD, 1000)  # exact ns, four clocks
    cocotb.start_soon(Clock(dut.clk, PERIOD, unit="ps").start(start_high=False))

    async def wait(n):
        if n:
            await ClockCycles(dut.clk, n)
            await Timer(PERIOD - LEAD, unit="ps")

    await wait(8)
    dut.rst_n.value = 1
    await wait(8)
    assert not spi._lead()  # the test already drives five ns before a rising edge
    host = StoreHost(SpiBus(chip.resume(spi.xfer), chip.resume(wait)))
    peer = await chip.bridge(prepare_usb)(host, 11)
    for _ in range(4096):
        await FallingEdge(dut.clk)
        dut.uio_in.value = usb_sample(peer, int(dut.uio_oe.value), int(dut.uio_out.value))
        if peer.done:
            break
    finished(peer)
    assert int(dut.uio_oe.value) & PAIR == 0
    await Timer(HALF_PS - LEAD, unit="ps")
    await chip.bridge(host.clear)()
    assert int(dut.uio_oe.value) == 0

    dut.uio_in.value = INACTIVE
    port = await chip.bridge(configure)(host)
    raw = packet(65)
    changes, expect = stimulus(raw)
    await RisingEdge(dut.clk)
    origin = get_sim_time("ps") + HALF_PS // 2
    for at in sorted(set(changes) | set(expect)):
        await Timer(origin + at * HALF_PS - get_sim_time("ps"), unit="ps")
        if at in changes:
            dut.uio_in.value = changes[at]
        if at in expect:
            assert int(dut.uio_oe.value) & 3 == 3
            assert int(dut.uio_out.value) & 3 == expect[at]
    await wait(200)
    assert await chip.bridge(port.poll_raw)() == (raw, True)
    assert await chip.bridge(port.poll_raw)() is None
    await chip.bridge(host.clear)()
    assert int(dut.uio_oe.value) == 0
