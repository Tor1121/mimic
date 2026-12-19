"""Send through TD, feed its level to RD and read back over SPI."""
import cocotb
from cocotb.triggers import RisingEdge, Timer

import test as chip
from exchange import Exchange48
from line48 import sample_frame
from mimic.store import StoreHost


@cocotb.test()
async def loop_back_ethernet(dut):
    _, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    body = bytes(range(117))

    def prepare():
        port = Exchange48(host, chip.EXAMPLES, 4, 6)
        port.listen()
        return port

    port = await chip.bridge(prepare)()
    drive = []

    async def cable():
        while True:
            await RisingEdge(dut.clk)
            await Timer(chip.CLK_NS // 4, unit="ns")
            enable = (int(dut.uio_oe.value) >> 4) & 3
            assert enable in (0, 3)
            if enable:
                level = int(dut.uio_out.value[4]) + 2 * int(dut.uio_out.value[5])
                drive.append(level)
                dut.uio_in.value = (level & 1) << 6
            else:
                dut.uio_in.value = 0
                if drive:
                    return

    monitor = cocotb.start_soon(cable())
    assert await chip.bridge(port.send)(body) == body
    await chip.cycles(dut, 6100)
    assert monitor.done()
    await monitor
    assert sample_frame(drive) == body
    assert await chip.bridge(port.sent)()
    assert await chip.bridge(port.poll)() == (body, True)
