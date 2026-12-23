# SPDX-License-Identifier: Apache-2.0
"""Send three frames on A while receiving good, damaged, good frames on B."""
import json
import os
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer
from cocotb.utils import get_sim_time

import test as chip
from check_channels import DUAL, RXD, TXD, check_pads, content, fr, frame_bytes, wire
from experiments.design2.startup.clear import clear_at_power_on
from mimic.spi import SpiBus
from mimic.store import StoreHost


async def power_on(dut):
    spi = chip.SpiMaster(dut)
    spi.half = 100  # 40 MHz system clock, four clocks per SPI half period
    spi.set_gpio_in(1 << (RXD-8), 1 << (RXD-8))
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.uio_in.value = 0
    cocotb.start_soon(Clock(dut.clk, 25, unit="ns").start(start_high=False))

    async def wait(n):
        if n:
            await ClockCycles(dut.clk, n)
            await Timer(20, unit="ns")

    await wait(8)
    dut.rst_n.value = 1
    await wait(8)
    assert spi._lead() == 0
    return spi, StoreHost(SpiBus(chip.resume(spi.xfer), chip.resume(wait)))


@cocotb.test()
async def independent_channels(dut):
    mode = os.environ["CHANNEL_MODE"]
    assert mode in ("e1", "off", "dual") and DUAL == (mode != "e1")
    route = int(mode == "dual")
    spi, host = await power_on(dut)
    data = [frame_bytes(content(70+k, 4)) for k in range(3)]
    incoming = [frame_bytes(content(80+k, 4)) for k in range(3)]
    lines = [fr.line_bits(d, "B") for d in incoming]
    lines[1][6 + 70 + 5] ^= 1  # one payload bit, leaving header and trailer intact
    wave = wire(lines, lead=120)

    def arm():
        assert host.bus.read(0x63) == host.bus.read(0x64) == 0
        clear_at_power_on(host)
        host.bus.write(0x63, route)
        assert host.bus.read(0x63) & 15 == route
        tx = fr.FlexRayTx(host, 0, TXD, channel="A")
        rx = fr.FlexRayRx(host, 1, RXD, channel="B")
        tx.send(data)
        return rx

    rx = await chip.bridge(arm)()
    await FallingEdge(dut.clk)
    start = get_sim_time("ps")
    idle = int(dut.ui_in.value) & 7
    assert idle & 3 == 1 and int(dut.uo_out.value) & 3 == 3

    async def check_spi():
        while True:
            await dut.ui_in.value_change
            assert int(dut.ui_in.value) & 7 == idle, "Host activity during transfer"

    guard = cocotb.start_soon(check_spi())
    txd, txen = [], []
    for level in wave:
        spi.set_gpio_in(level << (RXD-8), 1 << (RXD-8))
        await FallingEdge(dut.clk)
        assert int(dut.ui_in.value) == idle | level << (RXD-8)
        assert int(dut.uio_oe.value) == 0
        txd.append(int(dut.uo_out.value[0]))
        txen.append(int(dut.uo_out.value[1]))
    assert not guard.done() and get_sim_time("ps") - start == len(wave)*25000
    guard.cancel()
    await Timer(7500, unit="ps")
    got = await chip.bridge(rx.read)()
    assert len(got) == 3 and all(r["hcrc_ok"] for r in got)
    incoming[1][7] ^= 16
    assert [r["data"] for r in got] == incoming
    assert [r["crc_ok_host"] for r in got] == [True, False, True]
    checks = [r["crc_ok"] for r in got]
    reference = [fr.line_bits(d, "A") for d in data]
    first = txd.index(0)
    assert 0 < first < wave.index(0) < first + 4*len(reference[0])
    if route:
        assert checks == [True, False, True]
        check_pads(txd, txen, reference, 4)
    else:
        want = [v for v in reference[0] for _ in range(4)]
        trailer = (6 + 10 * len(data[0])) * 4
        assert txd[first:first+trailer] == want[:trailer]
        assert txd[first+trailer:first+len(want)] != want[trailer:]
    result = dict(mode=mode, route=route, first=first, quiet_clocks=len(wave), spi=idle,
                  verdicts=checks, tx=txd, enable=txen, rx=wave, received=got)
    with Path(os.environ["CHANNEL_CAPTURE"]).open("x") as f:
        json.dump(result, f, sort_keys=True, separators=(",", ":"))
        print(file=f)
