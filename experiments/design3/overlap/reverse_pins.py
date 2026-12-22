# SPDX-License-Identifier: Apache-2.0
"""Check an after-setup Ethernet report at real SPI, RX and USB pins."""
import json
import os

import cocotb
import test as chip

import overlap_pins as common
from reverse import Reverse
from reverse_trial import DEFAULT, ReverseTrial


@cocotb.test()
async def packet_to_endpoint(dut):
    host, wait = await common.start_dut(dut)
    port = await chip.bridge(Reverse)(host, 44, 1)
    await wait(24)
    report = bytes.fromhex(os.environ.get("OVERLAP_REPORT", DEFAULT.hex()))
    mode = os.environ.get("OVERLAP_MODE", "good")
    trial = ReverseTrial(report, mode=mode)
    dut._log.info("After setup, network peer chose %s, %s", report.hex(), mode)
    await common._drive(dut, trial)
    result = await chip.bridge(trial.check)(port)
    dut._log.info("REVERSE %s", json.dumps(result, sort_keys=True))
