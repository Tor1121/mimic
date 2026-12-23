"""Independent transactions at the pins of the SDF-annotated design."""
import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def transactions(dut):
    await Timer(1, unit="ps")
    from rx_examples import transactions_at_pins
    await transactions_at_pins(dut)
