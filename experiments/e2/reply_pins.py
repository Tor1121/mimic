# SPDX-License-Identifier: Apache-2.0
"""Measure the USB response from the actual SE0 to J transition to driven K."""
from fractions import Fraction
from hashlib import sha256

import cocotb
from cocotb.triggers import FallingEdge, ReadOnly, Timer
from cocotb.utils import get_sim_time
from check_forward import ACK, DM, DP, HALF, PAIR, PROGRAM, RD, TX, stimulus
from check_image import IMAGE
from mimic.drivers import e2_command
from overlap_pins import start_dut
from traffic import PERIOD
import test as chip

SERIAL = "018ee9f03ebd0662af7c7d8d8d7f063d370b1fb341d4f0cdb37c7ac6d0f2f9f2"


def peer(wave, phase, ppm):
    def stamp(i):
        return round(PERIOD * (333 + Fraction(phase, 32) + Fraction(i*1000000, 1000000+ppm)))

    assert wave[-12:] == [0]*8 + [1 << DP]*4
    edges = [(stamp(i), v) for i, v in enumerate(wave) if not i or v != wave[i-1]]
    assert edges[-1] == (stamp(len(wave)-4), 1 << DP)
    assert all(t % HALF for t, _ in edges)
    return edges


async def run(dut, phase, ppm, *, old=False, fault="clean"):
    first, rest = IMAGE["forward"].instructions[0], IMAGE["forward"].instructions[1:]
    assert first == 0x3ac1 and PROGRAM.instructions == [0x38c1, *rest]
    image = dict(IMAGE, forward=PROGRAM) if old else IMAGE
    frame, payload, wave = stimulus(333, fault)
    host, wait = await start_dut(dut)
    await chip.bridge(e2_command.arm)(host, image)
    await wait(24)
    events = peer(wave, phase, ppm)
    eop = events[-1][0]
    idle = int(dut.ui_in.value)
    assert idle & 3 == 1 and PERIOD == 2*HALF
    await FallingEdge(dut.clk)
    origin = get_sim_time("ps")

    async def send():
        pairs = [(t, v, 0) for t, v in events] + [(t, v << RD, 1) for t, v in frame.events]
        now, levels = 0, [1 << DP, 0]
        for t, v, index in sorted(pairs):
            if t != now:
                await Timer(t-now, unit="ps")
            now, levels[index] = t, v
            dut.uio_in.value = levels[0] | levels[1]
        assert levels == [1 << DP, 0]

    async def guard():
        await dut.ui_in.value_change
        raise AssertionError("Host pins changed during job")

    async def start_k():
        while True:
            await dut.uio_out.value_change
            await ReadOnly()
            if int(dut.uio_oe.value) == PAIR and int(dut.uio_out.value) >> DM & 3 == 1:
                return get_sim_time("ps") - origin

    source = cocotb.start_soon(send())
    watch = cocotb.start_soon(guard())
    first_k = cocotb.start_soon(start_k())
    ack, serial = [], []
    for i in range(8788):
        await FallingEdge(dut.clk)
        assert int(dut.ui_in.value) == idle
        oe = int(dut.uio_oe.value)
        if oe:
            assert oe == PAIR
            ack.append((i, int(dut.uio_out.value) >> DM & 3))
        serial.append(int(dut.uo_out.value[TX-8]))
    assert get_sim_time("ps") - origin == len(serial)*PERIOD
    assert not watch.done() and source.done()
    watch.cancel()
    await source
    gap = None
    if fault != "usb":
        assert first_k.done()
        k = await first_k
        gap = k - eop
        assert ack == list(enumerate([2] + [v for v in ACK for _ in range(4)], ack[0][0]))
        assert ack[1][1] == 1 and ack[1][0]*PERIOD + HALF == k
        if old:
            assert 7*PERIOD < gap < 8*PERIOD
        else:
            assert 8*PERIOD <= gap <= 26*PERIOD
    else:
        assert not ack and not first_k.done()
        first_k.cancel()
    if fault == "clean":
        assert serial.index(0) == 2966 and sha256(bytes(serial)).hexdigest() == SERIAL
    else:
        assert all(serial)
    await Timer(HALF-5000, unit="ps")
    got = await chip.bridge(e2_command.accepted_frame)(host)
    assert got == (frame.rx if fault != "eth" else None)
    dut._log.info("REPLY delay=%d phase=%d ppm=%d fault=%s eop_ps=%d gap_ps=%s serial=%d",
                  0 if old else 2, phase, ppm, fault, eop, gap, len(payload) if fault == "clean" else 0)


@cocotb.test()
async def early_control(dut):
    await run(dut, 23, -750, old=True)


@cocotb.test()
async def guarded(dut):
    await run(dut, 23, -750)


@cocotb.test()
async def independent_ack(dut):
    await run(dut, 9, 750, fault="eth")


@cocotb.test()
async def no_ack(dut):
    await run(dut, 23, -750, fault="usb")
