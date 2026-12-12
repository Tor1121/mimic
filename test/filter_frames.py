# SPDX-License-Identifier: Apache-2.0
"""The host port's spike filter at its edges, through the pins, with raw
frames written from docs/registers.md and no host library in between.

Where this file comes from: a second AI tool (Codex) was asked to find
faults in the branch that brought the filter in, having written none of it
(docs/ai-usage-log.md, December 12). It wrote the first version of these
tests, and two of them failed. Both failures were gaps between what the
page promised and what the proof assumed, not faults in the Verilog:

  - the page gave no shortest time for chip select to stay high between two
    transactions, and with the filter a pause of one sample is a spike;
  - the page said a spike shorter than a clock "changes nothing", but a
    level of SCK three samples long with a spike in its middle sample has
    no two samples alike in a row, and the filter never sees it.

The page now states both rules, and these tests hold the chip to them:
what must work, and (so that a change to the filter is noticed) what is
known not to.

    make COCOTB_TEST_MODULES=filter_frames      (in test/)
"""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

CLK_NS = 20
CSN, SCK, MOSI = 1, 2, 4            # ui_in bits 0, 1, 2
WRITE_INTE = bytes.fromhex("8b 34 12 00 00")
CLEAR_INTE = bytes.fromhex("8b 00 00 00 00")
READ_INTE = bytes.fromhex("0b 00 00 00 00")
READ_ID = bytes.fromhex("0e 00 00 00 00")
ID_REPLY = bytes.fromhex("f0 43 4d 49 4d")
FILTER_OFF = bytes.fromhex("8c 10 00 00 00")
FILTER_ON = bytes.fromhex("8c 00 00 00 00")


async def start(dut):
    dut.ena.value = 1
    dut.uio_in.value = 0
    dut.ui_in.value = CSN
    dut.rst_n.value = 0
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    await Timer(200, unit="ns")
    dut.rst_n.value = 1
    await Timer(200, unit="ns")
    await FallingEdge(dut.clk)


async def frame(dut, data, half=80, gap=80, spikes=False, pulse=None):
    """One transaction, mode 0. `gap`: how long chip select stays high
    after it. `spikes`: SCK and chip select both show the wrong level for
    18 ns in every half of SCK. `pulse`: (byte, bit, level of SCK, ns into
    that level), one place where SCK alone shows the wrong level for 12 ns."""
    dut.ui_in.value = 0
    await Timer(half, unit="ns")
    result = bytearray()
    for index, byte in enumerate(data):
        received = 0
        for bit in range(7, -1, -1):
            level = MOSI if (byte >> bit) & 1 else 0
            for clock in (0, SCK):
                dut.ui_in.value = level | clock
                if pulse is not None and pulse[:3] == (index, bit, 1 if clock else 0):
                    await Timer(pulse[3], unit="ns")
                    dut.ui_in.value = (level | clock) ^ SCK
                    await Timer(12, unit="ns")
                    dut.ui_in.value = level | clock
                    await Timer(half - pulse[3] - 12, unit="ns")
                elif spikes:
                    await Timer(40, unit="ns")
                    dut.ui_in.value = level | (clock ^ (CSN | SCK))
                    await Timer(18, unit="ns")
                    dut.ui_in.value = level | clock
                    await Timer(half - 58, unit="ns")
                else:
                    await Timer(half, unit="ns")
                if not clock:
                    received = 2 * received + int(dut.uo_out.value[3])
            dut.ui_in.value = level
        result.append(received)
    await Timer(half, unit="ns")
    dut.ui_in.value = CSN
    await Timer(gap, unit="ns")
    return bytes(result)


@cocotb.test()
async def filter_frames(dut):
    """SYSCFG keeps its five bits and no others; writes at a sixth of the
    clock with the filter on and at a quarter with it off, whichever was
    written last; a read with spikes on SCK and chip select; a write of
    three bytes, which is no write; the ID and another register after it
    all."""
    await start(dut)
    read = bytes.fromhex("0c 00 00 00 00")
    assert await frame(dut, read) == bytes.fromhex("f0 00 00 00 00")
    half = 60
    for value in (0xffffffff, 0xffffffe0, 16, 0, 15, 31, 0):
        await frame(dut, b"\x8c" + value.to_bytes(4, "little"), half)
        half = 40 if value & 16 else 60
        await frame(dut, bytes.fromhex("8c ff ff ff"), half)
        assert await frame(dut, read, spikes=half == 60) == bytes([240, value & 31, 0, 0, 0])
    await frame(dut, WRITE_INTE)
    assert await frame(dut, READ_ID) == ID_REPLY
    assert (await frame(dut, READ_INTE))[1:3] == b"\x34\x12"


@cocotb.test()
async def select_gap(dut):
    """How long chip select must stay high between two transactions
    (docs/registers.md, "SPI framing"): three clocks with the filter on,
    two with it off. With it on, 80 and 60 ns work at three points in the
    clock period. 25 ns is one sample: the filter takes it for a spike and
    the two transactions run into one. With the filter off 25 ns is
    enough, as it was before the chip had a filter."""
    await start(dut)

    async def pair(gap, phase):
        """A write, the pause, a read of the ID; then what the write left."""
        await frame(dut, CLEAR_INTE)
        await FallingEdge(dut.clk)
        await Timer(phase, unit="ns")
        await frame(dut, WRITE_INTE, gap=gap)
        reply = await frame(dut, READ_ID)
        inte = await frame(dut, READ_INTE)
        return reply == ID_REPLY and inte[1:3] == b"\x34\x12"

    for gap in (80, 60):
        for phase in (1, 7, 13):
            assert await pair(gap, phase), f"filter on, chip select high for {gap} ns, phase {phase} ns"
    assert not await pair(25, 20), "25 ns of chip select high was taken for a pause: the filter has changed"
    await frame(dut, FILTER_OFF)
    for phase in (1, 7, 13):
        assert await pair(40, phase), f"filter off, chip select high for 40 ns, phase {phase} ns"
    assert await pair(25, 20), "filter off, chip select high for 25 ns"
    await frame(dut, FILTER_ON)


@cocotb.test()
async def one_spike_inside_a_level_of_the_clock(dut):
    """The filter sees a level of SCK when two samples in a row show it.
    With a level five clocks long, one spike of 12 ns anywhere in it leaves
    two such samples: a write arrives and a read is answered rightly
    wherever the spike is, in a high level or a low one, from three points
    in the clock period. With a
    level three clocks long, the fastest for a write, a spike in the middle
    sample leaves none, and that bit is lost: on wires that put spikes on
    the clock itself, SCK must be slowed to a tenth of the clock."""
    await start(dut)

    async def write(half, pulse, phase=0):
        await frame(dut, CLEAR_INTE)
        await FallingEdge(dut.clk)
        if phase:
            await Timer(phase, unit="ns")
        await frame(dut, WRITE_INTE, half, pulse=pulse)
        return (await frame(dut, READ_INTE))[1:3] == b"\x34\x12"

    bad = []
    for phase in (0, 7, 13):
        for level in (1, 0):
            for at in range(4, 88, 12):
                if not await write(100, (1, 7, level, at), phase):
                    bad.append((phase, level, at))
    assert not bad, f"a level of 100 ns with one spike lost the write at (phase, level of SCK, ns into it): {bad}"

    # the same for a read: the spike in the first bit of the data, the answer right
    await frame(dut, WRITE_INTE)
    for phase in (0, 7, 13):
        for level in (1, 0):
            for at in range(4, 88, 12):
                await FallingEdge(dut.clk)
                if phase:
                    await Timer(phase, unit="ns")
                if (await frame(dut, READ_INTE, 100, pulse=(1, 7, level, at)))[1:3] != b"\x34\x12":
                    bad.append((phase, level, at))
    assert not bad, f"a level of 100 ns with one spike spoilt the read at (phase, level of SCK, ns into it): {bad}"

    assert await write(60, None), "a clean write at a sixth of the clock"
    # 60 ns high, sampled at 10, 30 and 50 ns: the spike is in the middle sample
    assert not await write(60, (1, 7, 1, 24)), \
        "a three-sample level with a spike in the middle sample was seen: the filter has changed"
    assert await write(60, None), "and the port is in order afterwards"


@cocotb.test()
async def miso_during_reset(dut):
    """MISO is low while reset is held, whatever the port was doing, and
    the port works with spikes on its wires straight after."""
    await start(dut)
    await frame(dut, FILTER_OFF)
    dut.rst_n.value = 0
    await Timer(100, unit="ns")
    assert int(dut.uo_out.value[3]) == 0
    dut.rst_n.value = 1
    await Timer(120, unit="ns")
    assert await frame(dut, bytes.fromhex("0c 00 00 00 00"), spikes=True) == bytes.fromhex("f0 00 00 00 00")
