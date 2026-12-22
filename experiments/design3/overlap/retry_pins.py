# SPDX-License-Identifier: Apache-2.0
"""One pin-level run with changing input, retries and both DATA PIDs."""
import json
import os

import cocotb
import test as chip

import overlap_pins as common
from retry import Retrying
from retry_trial import RetryTrial
from reverse_trial import DEFAULT, ReverseTrial
from traffic import PERIOD


class Chain:
    """Concatenate without a clock stop or a host operation at a boundary."""
    def __init__(self, peers):
        self.events = []
        self.cycles = 0
        for peer in peers:
            self.events.extend((self.cycles * PERIOD + t, value) for t, value in peer.events)
            self.cycles += peer.cycles
        self.peers = iter(peers)
        self.current = next(self.peers)

    def pads(self, out, oe):
        if len(self.current.wire) == self.current.cycles:
            self.current = next(self.peers)
        return self.current.pads(out, oe)


@cocotb.test()
async def retry_reports(dut):
    host, wait = await common.start_dut(dut)
    port = await chip.bridge(Retrying)(host, format="udp_repeat")
    await wait(24)
    first = bytes.fromhex(os.environ.get("OVERLAP_REPORT", DEFAULT.hex()))
    peers = [RetryTrial(first, ("pid", "missing"), format="udp_repeat", distract=True),
             ReverseTrial(bytes(8), mode="fcs", format="udp_repeat", toggle=1),
             RetryTrial(b"\xff"*8, ("late_j", "late"), format="udp_repeat", toggle=1,
                        phase=2, distract=True),
             RetryTrial(b"\x5a"*8, (), format="udp_repeat", phase=3)]
    group = Chain(peers)
    dut._log.info("Starting %d clocks without SPI", group.cycles)
    await common._drive(dut, group)
    for peer in peers:
        dut._log.info("RETRY %s", json.dumps(peer.check_wire(), sort_keys=True))
    status = await chip.bridge(port.status)()
    assert status == dict(pending=False, data1=True, bad_frame_seen=True, retry=False)
    dut._log.info("PASS seven DATA packets, three reports, bad frame skipped")
