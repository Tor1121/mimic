"""Observe the original pad-reset stimulus without moving its 1 ns assertion."""
import cocotb
from cocotb.triggers import FallingEdge, First, RisingEdge, Timer, ValueChange
from cocotb.utils import get_sim_time


async def observe(dut):
    # Ignore the initial reset. The test releases reset, programs all eight
    # output enables, then asserts reset between clock edges.
    await RisingEdge(dut.rst_n)
    await FallingEdge(dut.rst_n)
    start = get_sim_time(unit="ps")
    with open("release.txt", "x") as log:
        def sample(kind):
            print(kind, get_sim_time(unit="ps") - start, dut.rst_n.value,
                  dut.uio_oe.value, dut.uo_out.value, file=log, flush=True)

        sample("assert")
        for end in (1000, 100000):
            while (remaining := start + end - get_sim_time(unit="ps")) > 0:
                await First(ValueChange(dut.uio_oe), ValueChange(dut.uo_out),
                            ValueChange(dut.rst_n), Timer(remaining, unit="ps"))
                sample("event")
            sample("sample")


async def measure(dut, body):
    trace = cocotb.start_soon(observe(dut))
    try:
        await body(dut)
    finally:
        # On a failed assertion the test returns before the pins settle.
        # Leave its clock running and reset asserted while we finish tracing.
        # The original exception still reaches the regression manager.
        if not trace.done():
            await Timer(101, unit="ns")
        if trace.done():
            await trace
