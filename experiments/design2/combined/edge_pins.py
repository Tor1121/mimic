"""Exercise one abrupt phase change through the receiver and the SPI pins."""
import cocotb
from cocotb.triggers import RisingEdge, Timer
from cocotb.utils import get_sim_time

from edge_cases import shifted
from long_frame import RD, listen
from test_ethernet_store_rx import packet
import test as chip
from mimic.store import StoreHost


@cocotb.test()
async def phase_step(dut):
    _, bus, _ = await chip.start(dut)
    port = await chip.bridge(listen)(StoreHost(bus))
    raw = packet(64)
    assert raw[0] == 0x02
    for index, displacement in enumerate([7.25, 7.5, 7.25]):
        if index:
            await chip.bridge(port.listen)()
        await RisingEdge(dut.clk)
        origin = get_sim_time("ps")
        for when, level in shifted(raw, displacement):
            # Preserve the phase relative to the receiver clock. None of
            # these transitions lands on a rising or falling clock edge.
            assert when % 2000
            tick = origin + round(when * chip.CLK_NS * 500 / 2000)
            await Timer(tick - get_sim_time("ps"), unit="ps")
            dut.uio_in.value = level << RD
        await chip.cycles(dut, 200)
        damaged = bytes([0x22]) + raw[1:]
        expected = (damaged, False) if displacement == 7.5 else (raw, True)
        assert await chip.bridge(port.poll_raw)() == expected
        assert await chip.bridge(port.poll_raw)() is None
