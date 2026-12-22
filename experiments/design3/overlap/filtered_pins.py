# SPDX-License-Identifier: Apache-2.0
"""Check the fixed-flow filter end to end through the digital package."""
import json
import os

import cocotb
import test as chip

from filtered import Filtered
from filtered_trial import group
import overlap_pins as common
from retry_pins import Chain
from reverse_trial import DEFAULT


@cocotb.test()
async def filter_reports(dut):
    host, wait = await common.start_dut(dut)
    fmt = os.environ.get("OVERLAP_FORMAT", "udp_repeat")
    port = await chip.bridge(Filtered)(host, format=fmt)
    await wait(24)
    report = bytes.fromhex(os.environ.get("OVERLAP_REPORT", DEFAULT.hex()))
    peers = list(group(fmt, report))
    chain = Chain(peers)
    dut._log.info("Starting %d clocks without SPI", chain.cycles)
    await common._drive(dut, chain)
    for peer in peers:
        dut._log.info("FILTER %s", json.dumps(peer.check_wire(), sort_keys=True))
    status = await chip.bridge(port.status)()
    assert status == dict(pending=False, data1=True, bad_frame_seen=True, retry=False)
    dut._log.info("PASS three reports and five correct-FCS rejections")
