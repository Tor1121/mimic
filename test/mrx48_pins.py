"""10BASE-T receive on uio[6], with 4.8 bench clocks per bit."""
import zlib

import cocotb
from cocotb.triggers import Timer

import test as chip
from mimic.asm import assemble
from mimic.drivers.ethernet import Ethernet


@cocotb.test()
async def receive_at_48_mhz(dut):
    _, _, host = await chip.start(dut)
    tx = assemble((chip.EXAMPLES / "ethernet_tx.pio").read_text())
    rx = assemble((chip.EXAMPLES / "ethernet_rx.pio").read_text())

    def listen():
        host.manchester_rx_clock(48)
        port = Ethernet(host, tx, rx, td=4, rd=6, pulse_log2=None)
        port.listen()
        return port

    port = await chip.bridge(listen)()
    payload = bytes(range(60))
    fcs = zlib.crc32(payload).to_bytes(4, "little")
    # A sender that drives both half bits, independently of the input clock.
    half = chip.CLK_NS * 2400   # ps, 2.4 clocks
    await Timer(half // 7, unit="ps")
    for byte in b"\x55" * 7 + b"\xd5" + payload + fcs:
        for bit in range(8):
            level = (byte >> bit) & 1
            for value in (1 - level, level):
                dut.uio_in.value = value << 6
                await Timer(half, unit="ps")
    dut.uio_in.value = 1 << 6
    await Timer(6 * half, unit="ps")
    dut.uio_in.value = 0
    await chip.cycles(dut, 80)
    assert await chip.bridge(port.poll)() == (payload, True)
