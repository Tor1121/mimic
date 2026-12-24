"""One SPI upload. Six USB full-speed frames with GPIO0 held low."""
from functools import partial

import cocotb

from automatic import Endpoint, REQUESTS
from mimic import regs
from package_io import chip, drive, load
from repeat import arm


@cocotb.test()
async def timed_reports(dut):
    host = await load(dut, partial(arm, cadence="sof", first_frame=2046))
    endpoint = Endpoint(first_frame=2046)
    count = len(REQUESTS)
    digest = await drive(dut, endpoint, 48_000 * count + endpoint.window)
    assert len(endpoint.rows) == count and endpoint.line is None
    assert [row["frame"] for row in endpoint.rows] == [2046, 2047, 0, 1, 2, 3]
    assert all(row["until_next"] == 48_000 for row in endpoint.rows[:-1])
    assert await chip.bridge(host.bus.read)(regs.IRQ) == 0
    assert await chip.bridge(host.page_busy)() == 0
    dut._log.info("Frame starts and checked reports %s. Pin trace %s", endpoint.rows, digest)
