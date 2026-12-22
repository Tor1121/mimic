"""Use the pin assertions to qualify the VCD before reporting power."""
import os
from fractions import Fraction

import cocotb
from cocotb.triggers import ClockCycles
import test
import test_experiment


@cocotb.test()
async def activity(dut):
    test.CLK_NS = Fraction(20834, 1000)
    case = os.environ["ACTIVITY"]
    if case == "idle":
        await test.start(dut)
        await ClockCycles(dut.clk, 2048)
        assert int(dut.uio_oe.value) == 0
    elif case == "uart":
        await test.uart_transmit.func(dut)
    elif case == "usb":
        await test_experiment.full_speed_usb_over_spi.func(dut)
    else:
        raise ValueError(case)
