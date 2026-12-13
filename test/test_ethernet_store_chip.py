# SPDX-License-Identifier: Apache-2.0
"""Receive through uio[6] and read through the actual SPI pins.

From test/ run
    PYTHONPATH=../sw/tests make COCOTB_TEST_MODULES=test_ethernet_store_chip
"""
import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import test as chip
from eth_10base_t import edges, frame
from mimic.asm import assemble
from mimic.drivers.ethernet import StoreEthernet
from mimic.store import StoreHost


@cocotb.test()
async def full_size_ethernet_frame_into_the_store(dut):
    _, bus, _ = await chip.start(dut)
    tx = assemble((chip.EXAMPLES / "ethernet_tx.pio").read_text())
    rx = assemble((chip.EXAMPLES / "ethernet_store_rx.pio").read_text())

    def setup():
        eth = StoreEthernet(StoreHost(bus), tx, rx, td=4, rd=6)
        eth.listen()
        return eth

    eth = await chip.bridge(setup)()
    header = bytes.fromhex("02004d696d63 02abcd123456 0800")
    raw = frame(header + random.Random(7).randbytes(1500))
    assert len(raw) == 1518
    # As in ethernet_both_ways, scale the physical times to four bench
    # clocks per bit. Leave SPI completely idle throughout the burst.
    start = get_sim_time("ps")
    for when, level in edges(raw, start=503.7, jitter=12.5, ppm=-100):
        edge = start + round(when * chip.CLK_NS / 25 * 1000)
        await Timer(edge - get_sim_time("ps"), unit="ps")
        dut.uio_in.value = level << 6
    await chip.cycles(dut, 500)
    assert await chip.bridge(eth.poll_raw)() == (raw, True)
