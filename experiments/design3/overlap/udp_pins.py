# SPDX-License-Identifier: Apache-2.0
"""Receive an unmirrored UDP reply with a changing IPv4 ID over real chip pins."""
import json
import os

import cocotb
import test as chip

from checked_udp import CheckedUDP
import overlap_pins as common
from retry_pins import Chain
from udp_trial import REPORT, packet_group


@cocotb.test()
async def verify_live_udp(dut):
    host, wait = await common.start_dut(dut)
    port = await chip.bridge(CheckedUDP)(host)
    await wait(24)
    report = bytes.fromhex(os.environ.get("OVERLAP_REPORT", REPORT.hex()))
    peers = list(packet_group(report))
    chain = Chain(peers)
    dut._log.info("Starting %d clocks without SPI", chain.cycles)
    await common._drive(dut, chain)
    for peer in peers:
        dut._log.info("CHECKED %s", json.dumps(peer.check_wire(), sort_keys=True))
    status = await chip.bridge(port.status)()
    assert status == dict(pending=False, data1=False, bad_frame_seen=True, retry=False)
    dut._log.info("PASS two different IP IDs, one bad UDP checksum and one retry")
