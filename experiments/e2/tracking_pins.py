# SPDX-License-Identifier: Apache-2.0
"""Drive the edge-tracking command through the actual SPI and pad ports."""
from hashlib import sha256
import cocotb
from cocotb.triggers import FallingEdge, ReadOnly, Timer
from cocotb.utils import get_sim_time

from check_forward import ACK, DM, DP, PAIR, RD, TX, stimulus
from check_image import IMAGE
from mimic import regs
from mimic.drivers import e2_command
from mimic.host import Host
from overlap_pins import start_dut
from reply_pins import SERIAL, peer
from traffic import PERIOD
import test as chip


async def run(dut, phase, ppm, fault):
    frame, _, usb = stimulus(333, fault)
    edges = peer(usb, phase, ppm)
    assert edges[-2][1] == 0 and edges[-1][1] == 1 << DP
    host, wait = await start_dut(dut)
    host = Host(host.bus)
    await chip.bridge(e2_command.arm)(host, IMAGE)
    await wait(24)
    await FallingEdge(dut.clk)
    origin = get_sim_time("ps")
    idle = int(dut.ui_in.value)
    assert idle & 3 == 1

    async def peer_signals():
        seq = [(t, v, 0) for t, v in edges] + [(t, v << RD, 1) for t, v in frame.events]
        time, pins = 0, [1 << DP, 0]
        for when, level, lane in sorted(seq):
            if when > time:
                await Timer(when-time, unit="ps")
            time, pins[lane] = when, level
            dut.uio_in.value = pins[0] | pins[1]
        assert pins == [1 << DP, 0]

    async def host_change():
        await dut.ui_in.value_change
        raise AssertionError("SPI changed")

    async def first_k():
        while True:
            await dut.uio_out.value_change
            await ReadOnly()
            if int(dut.uio_oe.value) == PAIR and (int(dut.uio_out.value) >> DM & 3) == 1:
                return get_sim_time("ps") - origin

    source = cocotb.start_soon(peer_signals())
    guard = cocotb.start_soon(host_change())
    answer = cocotb.start_soon(first_k())
    ack, serial = [], []
    reset = fault == "reset"
    for i in range(529 if reset else 8788):
        await FallingEdge(dut.clk)
        assert int(dut.ui_in.value) == idle
        oe = int(dut.uio_oe.value)
        if oe:
            assert oe == PAIR
            ack.append((i, int(dut.uio_out.value) >> DM & 3))
        serial.append(int(dut.uo_out.value[TX-8]))
    assert not guard.done() and get_sim_time("ps")-origin == len(serial)*PERIOD
    guard.cancel()
    if reset:
        assert not source.done() and not answer.done() and not ack and all(serial)
        source.cancel()
        answer.cancel()
        await Timer(2, unit="ns")
        dut.rst_n.value = 0
        dut.uio_in.value = 1 << DP
        await chip.cycles(dut, 6)
        assert int(dut.uio_oe.value) == 0
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        await wait(80)

        def check_reset():
            assert not host.bus.read(regs.CTRL) & 15
            for addr in (regs.IRQ, regs.CRC_ROUTE, regs.CRC_AUX, regs.PAGE_LOAD, regs.STREAM_RX):
                assert host.bus.read(addr) == 0, hex(addr)

        await chip.bridge(check_reset)()
        dut._log.info("TRACK reset at 529, idle CRCs, page and stream")
        return
    assert source.done()
    await source
    gap = None
    if fault != "usb":
        raw_se0 = (edges[-2][0] + PERIOD//2)//PERIOD
        k = raw_se0 + 21
        assert ack == list(enumerate([2] + [v for v in ACK for _ in range(4)], k-1))
        assert answer.done()
        at = await answer
        assert at == k*PERIOD + PERIOD//2
        gap = int(at - edges[-1][0])
        assert 8*PERIOD <= gap <= 26*PERIOD
    else:
        assert not ack and not answer.done()
        answer.cancel()
    if fault == "clean":
        assert serial.index(0) == 2966 and sha256(bytes(serial)).hexdigest() == SERIAL
    else:
        assert all(serial)
    await Timer(PERIOD//2-5000, unit="ps")
    got = await chip.bridge(e2_command.accepted_frame)(host)
    assert got == (frame.rx if fault != "eth" else None)
    dut._log.info("TRACK ppm=%d fault=%s gap_ps=%s serial=%d",
                  ppm, fault, gap, 64 if fault == "clean" else 0)


@cocotb.test()
async def slow_peer(dut):
    await run(dut, 23, -2500, "clean")


@cocotb.test()
async def fast_peer(dut):
    await run(dut, 9, 2500, "clean")


@cocotb.test()
async def damaged_frame(dut):
    await run(dut, 23, -2500, "eth")


@cocotb.test()
async def damaged_command(dut):
    await run(dut, 9, 2500, "usb")


@cocotb.test()
async def interrupted(dut):
    await run(dut, 23, -2500, "reset")
