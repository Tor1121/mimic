"""Receive a jittered frame through pad 6 and check the verdict over SPI."""
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import test as chip
from mimic.asm import assemble
from mimic.drivers.ethernet import Ethernet
from mimic.peers_eth import Cable


@cocotb.test()
async def follow_the_sender(dut):
    _, _, host = await chip.start(dut)
    tx = assemble((chip.EXAMPLES / "ethernet_tx.pio").read_text())
    rx = assemble((chip.EXAMPLES / "ethernet_rx.pio").read_text())

    def setup():
        host.manchester_rx_clock(48, follow=True)
        port = Ethernet(host, tx, rx, td=4, rd=6, pulse_log2=None)
        port.listen()
        return port

    port = await chip.bridge(setup)()
    body = bytes(range(99))
    line = Cable(sample_ns=500 / 48, seed=172)
    line.send(body, bit_ns=100 / 1.0001, jitter=12.5)
    start = get_sim_time("ps")
    for ns, level in line.edges:
        at = start + round(ns * chip.CLK_NS * 48)
        await Timer(at - get_sim_time("ps"), unit="ps")
        dut.uio_in.value = level << 6
    await chip.cycles(dut, 100)
    assert await chip.bridge(port.poll)() == (body, True)
