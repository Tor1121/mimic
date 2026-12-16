"""Time MISO release directly on the RTL pins, without a model or replay."""

from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer

from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.spi_target import SpiTarget
from mimic.host import Host


class Setup:
    """Bus writes for one machine, including the two sequencer clocks."""

    def __init__(self):
        self.cycles = []

    def write(self, addr, data):
        self.cycles.append((addr, data))
        if R.is_sequenced(addr):
            self.cycles.extend([None, None])


@cocotb.test()
async def watchdog_releases_miso(dut):
    """An empty TX queue answers FF. Time the release after the last bit."""
    source = Path(__file__).resolve().parents[2] / "sw/examples/spi_target.pio"
    setup = Setup()
    SpiTarget(Host(setup), 0, assemble(source.read_text())["spi_target"], 0, 3, quiet_log2=4)
    sck, cs, miso = 2, 4, 8
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.rst_n.value = 0
    dut.bus_we.value = dut.bus_re.value = 0
    dut.bus_addr.value = dut.bus_wdata.value = dut.pads_in.value = 0
    for _ in range(3):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)

    async def tick(pads, write=None):
        await FallingEdge(dut.clk)
        dut.pads_in.value = pads
        dut.bus_we.value = int(write is not None)
        if write is not None:
            dut.bus_addr.value, dut.bus_wdata.value = write
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        return int(dut.pads_oe.value)

    for write in setup.cycles:
        await tick(cs, write)
    for _ in range(20):
        assert await tick(cs) == 0
    for _ in range(18):
        await tick(0)
    for bit in range(7, -1, -1):
        mosi = (0x55 >> bit) & 1
        for level in (0, sck):
            for _ in range(6):
                assert await tick(mosi | level) == miso
                assert int(dut.pads_out.value) & miso

    # Count from CS rising with SCK falling. Six clocks finish the byte
    # and reach WAIT, then 16 stalled ticks, the vector and JMP PIN.
    # SET PINDIRS releases the line on the next clock.
    release = 6 + (1 << 4) + 2
    for offset in range(30):
        oe = await tick(cs | mosi)
        expected = miso if offset < release else 0
        assert oe == expected, f"CS high +{offset}: OE {oe:#04x}, expected {expected:#04x}"
