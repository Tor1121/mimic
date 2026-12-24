# SPDX-License-Identifier: Apache-2.0
"""Literal report.bin upload over SPI at one eighth of the system clock."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge
from cocotb.utils import get_sim_time

from board_image import image
from load_report import IDLE, STOPPED, load_after_reset
from mimic import regs
from mimic.spi import SpiBus
from package_io import PERIOD, chip, drive, exchange
from retry_bench import RetryingEndpoint


@cocotb.test()
async def image_over_spi(dut):
    # The desktop side generates the cold-start image before chip reset.
    blob = image("recover")
    commands = sum(blob[i] != IDLE for i in range(8, len(blob) - 32, 5))
    expected = commands + len(STOPPED) + 2  # preflight also reads ID and PINS
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 1
    dut.uio_in.value = 8
    cocotb.start_soon(Clock(dut.clk, PERIOD, unit="ps").start(start_high=False))
    await ClockCycles(dut.clk, 12)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 12)
    send, wait = chip.resume(exchange), chip.resume(chip.cycles)
    digest = sha256()
    count = 0

    def transfer(data):
        nonlocal count
        count += 1
        digest.update(bytes([len(data)]) + data)
        return send(dut, data, 4)

    bus = SpiBus(transfer, lambda n: wait(dut, n))
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "report.bin"
        path.write_bytes(blob)
        start = get_sim_time("ps")
        mode = await chip.bridge(load_after_reset)(bus, str(path))
    assert mode == "recover" and count == expected
    dut._log.info("Board image %s, %d bytes. %d transactions %s, %.1f clocks.",
                  sha256(blob).hexdigest(), len(blob), count, digest.hexdigest(),
                  (get_sim_time("ps") - start) / PERIOD)
    peer = RetryingEndpoint(first_frame=0)
    pins = await drive(dut, peer, 53_000)
    assert len(peer.rows) == 1 and peer.line is None
    assert count == expected
    assert pins == peer.digest.hexdigest()
    assert await chip.bridge(bus.read)(regs.INTR) == 0xF0
    assert await chip.bridge(bus.read)(regs.PAGE_LOAD) == 0
    dut._log.info("Checked report %s. Pin trace %s", peer.rows[0], pins)
