# SPDX-License-Identifier: Apache-2.0
"""SPI setup. Three framed polls across wrap with a retransmitted DATA0."""
from functools import partial

import cocotb

from mimic import regs
from package_io import chip, drive, load
from repeat import arm
from retry_bench import FRAMES, WINDOW, RetryingEndpoint


@cocotb.test()
async def recovered_report(dut):
    setup = partial(arm, cadence="sof", first_frame=FRAMES[0], ack_retry=True, early_grant=True)
    host = await load(dut, setup)
    endpoint = RetryingEndpoint()
    digest = await drive(dut, endpoint, 48_000 * len(FRAMES) + WINDOW)
    assert len(endpoint.rows) == len(FRAMES) and endpoint.line is None
    assert digest == endpoint.digest.hexdigest()
    assert await chip.bridge(host.bus.read)(regs.INTR) == 0xF0
    assert await chip.bridge(host.page_busy)() == 0
    dut._log.info("Checked polls %s. Pin trace %s", endpoint.rows, digest)
