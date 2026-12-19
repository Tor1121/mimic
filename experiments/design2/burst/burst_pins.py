"""Drive pad 6 while the SPI host is silent. Read the burst through the actual chip pins."""
import os
from zlib import crc32

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from burst import Burst, Frame
from mimic.peers_eth import Cable
from mimic.store import StoreHost
import test as chip


@cocotb.test()
async def receive_without_host(dut):
    _, spi, _ = await chip.start(dut)
    mhz = int(os.environ.get("BURST_MHZ", "40"))

    def arm():
        port = Burst(StoreHost(spi), 6, mhz=mhz)
        port.arm(3, 70, 1000)
        return port

    port = await chip.bridge(arm)()
    peer = Cable(sample_ns=500 / mhz)
    want = []
    for index, length in enumerate((60, 61, 66)):
        body = bytes(range(length))
        fcs = (crc32(body) ^ (index == 1)).to_bytes(4, "little")
        want.append(Frame(body + fcs, index != 1, False))
        peer.send(body, crc=fcs, gap=9300)
    # Keep the ratio of bit period to chip period on this bench's clock.
    start = get_sim_time("ps")
    for ns, high in peer.edges:
        edge = start + round(ns * chip.CLK_NS * mhz)
        await Timer(edge - get_sim_time("ps"), unit="ps")
        dut.uio_in.value = high << 6
    await chip.cycles(dut, 60)
    assert await chip.bridge(port.read)() == want
