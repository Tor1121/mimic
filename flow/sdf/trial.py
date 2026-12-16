"""Import only the existing UART test and set its clock and drive phase."""
import json
from pathlib import Path

from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

import test
from test import uart_transmit  # noqa: F401  (cocotb discovery)

period = json.loads((Path(__file__).resolve().parents[2] / "src/config.json").read_text())["CLOCK_PERIOD"]


class IdleLowClock(Clock):
    def start(self):
        return super().start(start_high=False)  # establish inputs before first rise


async def before_next_edge(signal, count):
    await ClockCycles(signal, count)
    await Timer(period - test.LEAD_NS, unit="ns")


# UART uses ClockCycles for reset and host waits. Its SPI intervals are
# integral cycles. record() still samples on the original RisingEdge.
test.CLK_NS = period
test.Clock = IdleLowClock
test.ClockCycles = before_next_edge
