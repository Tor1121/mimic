# SPDX-License-Identifier: Apache-2.0
"""Check a complete command at the top-level pins with a stationary SPI bus."""
from hashlib import sha256
import cocotb
from cocotb.triggers import FallingEdge, Timer
from cocotb.utils import get_sim_time
import test as chip

from check_forward import ACK, DM, DP, DUAL, HALF, PAIR, RD, TX, arm, expected, stimulus
from overlap_pins import start_dut
from traffic import PERIOD


async def wires(dut, traffic, usb, offset):
    """Drive each async edge at its own timestamp. Record every output clock."""
    level = 0
    direct = 1 << DP
    await FallingEdge(dut.clk)
    origin = get_sim_time("ps")
    idle = int(dut.ui_in.value)
    assert idle & 3 == 1

    async def incoming():
        nonlocal level
        for ps, value in traffic.events:
            await Timer(origin + ps - get_sim_time("ps"), unit="ps")
            level = value << RD
            dut.uio_in.value = direct | level

    async def guard():
        await dut.ui_in.value_change
        raise AssertionError("SPI or dedicated inputs moved during the job")

    source = cocotb.start_soon(incoming())
    monitor = cocotb.start_soon(guard())
    ack, serial = [], []
    for i in range(traffic.rx_end + 6000):
        direct = usb[i-offset] if offset <= i < offset + len(usb) else 1 << DP
        dut.uio_in.value = direct | level
        await FallingEdge(dut.clk)
        assert int(dut.ui_in.value) == idle
        oe = int(dut.uio_oe.value)
        if oe:
            assert oe == PAIR and not offset <= i < offset + len(usb)
            ack.append((i, int(dut.uio_out.value) >> DM & 3))
        serial.append(int(dut.uo_out.value[TX-8]))
    assert not monitor.done()
    monitor.cancel()
    assert source.done() and not level and not oe
    await source
    assert get_sim_time("ps") - origin == len(serial)*PERIOD
    await Timer(HALF - 5000, unit="ps")
    return ack, serial


async def job(dut, offset, fault):
    traffic, payload, usb = stimulus(offset, fault)
    host, wait = await start_dut(dut)
    eth = await chip.bridge(arm)(host)
    await wait(24)
    ack, serial = await wires(dut, traffic, usb, offset)
    raw, good = await chip.bridge(eth.poll_raw)()
    assert raw == traffic.rx
    assert good == (fault in ("clean", "usb") and (DUAL or offset >= 114))
    reference = list(enumerate([2] + [x for x in ACK for _ in range(4)], offset + len(usb) + 3))
    assert ack == (reference if fault in ("clean", "eth") and (DUAL or offset < 114) else [])
    first = None
    if DUAL and fault == "clean":
        first = serial.index(0)
        assert first > traffic.rx_nominal_ps[-1] // PERIOD
        entire = [1] * len(serial)
        for i, byte in enumerate(payload):
            idx = first + i*81 + 2*(i//4)
            entire[idx:idx+80] = expected([byte])
        assert serial == entire
        assert await chip.bridge(lambda: (host.tx_level(3), host.rx_level(2)))() == (0, 0)
    else:
        assert all(serial)
    dut._log.info("RELEASE dual=%d start=%d fault=%s silent=%d ethernet=%d ack=%d uart=%s sha256=%s",
                  DUAL, offset, fault, len(serial), good, len(ack), first, sha256(bytes(serial)).hexdigest())


@cocotb.test()
async def early(dut):
    await job(dut, 25, "clean")


@cocotb.test()
async def late(dut):
    await job(dut, 333, "clean")


@cocotb.test()
async def corrupt_usb(dut):
    await job(dut, 333, "usb")


@cocotb.test()
async def corrupt_ethernet(dut):
    await job(dut, 333, "eth")
