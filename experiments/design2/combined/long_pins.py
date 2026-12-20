"""Drive the sliced 10BASE-T signal through pad 6 with the host silent."""
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from eth_10base_t import edges
from long_frame import RD, listen, traffic
import test as chip
from mimic.store import StoreHost


@cocotb.test()
async def recover_and_fill_store(dut):
    _, bus, _ = await chip.start(dut)
    port = await chip.bridge(listen)(StoreHost(bus))
    for raw, ppm, good in traffic():
        if good:
            await chip.bridge(port.listen)()
        # A 10 Mbit/s bit takes 4.8 clocks. Use integer picoseconds on
        # the test bench, rounding the absolute time of each transition.
        origin = get_sim_time("ps")
        for ns, level in edges(raw, start=503.7, ppm=ppm, jitter=12.5, seed=len(raw)):
            tick = origin + round(ns * chip.CLK_NS * 48)
            await Timer(tick - get_sim_time("ps"), unit="ps")
            dut.uio_in.value = level << RD
        await chip.cycles(dut, 200)
        assert await chip.bridge(port.poll_raw)() == (raw, good)
        assert await chip.bridge(port.poll_raw)() is None
