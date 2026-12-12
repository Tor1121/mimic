"""Run with make chip COCOTB_TEST_MODULES=filter_frames."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import Timer, FallingEdge


async def start(dut):
    dut.ena.value = 1
    dut.uio_in.value = 0
    dut.ui_in.value = 1
    dut.rst_n.value = 0
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    await Timer(200, unit="ns")
    dut.rst_n.value = 1
    await Timer(200, unit="ns")
    await FallingEdge(dut.clk)


async def frame(dut, data, half=80, gap=80, spikes=False, pulse=0):
    """Mode 0, with optional isolated CS and SCK inversions."""
    dut.ui_in.value = 0
    await Timer(half, unit="ns")
    result = bytearray()
    for byte in data:
        received = 0
        for bit in range(7, -1, -1):
            level = ((byte >> bit) & 1) << 2
            for clock in (0, 2):
                dut.ui_in.value = level | clock
                if pulse and clock and len(result) == 1 and bit == 7:
                    # 60 ns plateau sampled at +10, +30 and +50 ns.
                    await Timer(24, unit="ns")
                    dut.ui_in.value = (level | clock) ^ pulse
                    await Timer(12, unit="ns")
                    dut.ui_in.value = level | clock
                    await Timer(24, unit="ns")
                elif spikes:
                    await Timer(40, unit="ns")
                    dut.ui_in.value = level | (clock ^ 3)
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
    dut.ui_in.value = 1
    await Timer(gap, unit="ns")
    return bytes(result)


@cocotb.test()
async def filter_frames(dut):
    await start(dut)
    read = bytes.fromhex("0c 00 00 00 00")
    assert await frame(dut, read) == bytes.fromhex("f0 00 00 00 00")
    half = 60
    for value in (0xffffffff, 0xffffffe0, 16, 0, 15, 31, 0):
        await frame(dut, b"\x8c" + value.to_bytes(4, "little"), half)
        half = 40 if value & 16 else 60
        await frame(dut, bytes.fromhex("8c ff ff ff"), half)
        assert await frame(dut, read, spikes=half == 60) == bytes([240, value & 31, 0, 0, 0])
    await frame(dut, bytes.fromhex("8b 34 12 00 00"))
    assert await frame(dut, bytes.fromhex("0e 00 00 00 00")) == bytes.fromhex("f0 43 4d 49 4d")
    assert (await frame(dut, bytes.fromhex("0b 00 00 00 00")))[1:3] == b"\x34\x12"


@cocotb.test()
async def select_gap(dut):
    """Both CS edges are at least four clocks from SCK. Sweep CS high time."""
    await start(dut)
    for gap in (80, 40, 25):
        await FallingEdge(dut.clk)
        await frame(dut, bytes.fromhex("8b 34 12 00 00"), gap=gap)
        reply = await frame(dut, bytes.fromhex("0e 00 00 00 00"))
        inte = await frame(dut, bytes.fromhex("0b 00 00 00 00"))
        dut._log.info("gap=%d ns ID frame=%s INTE frame=%s", gap, reply.hex(), inte.hex())
        assert inte[1:3] == b"\x34\x12"
        assert reply == bytes.fromhex("f0 43 4d 49 4d")


@cocotb.test()
async def isolated_clock_pulse(dut):
    """One 12 ns low, 24 ns clear of both real edges at clk/6."""
    await start(dut)
    for pulse in (0, 2):
        await frame(dut, bytes.fromhex("8b 34 12 00 00"), 60, pulse=pulse)
        reply = await frame(dut, bytes.fromhex("0b 00 00 00 00"))
        dut._log.info("pulse=%d INTE frame=%s", pulse, reply.hex())
        assert reply[1:3] == b"\x34\x12"
        await frame(dut, bytes.fromhex("8b 00 00 00 00"))


@cocotb.test()
async def miso_during_reset(dut):
    """Pin regression for the reset level, independent of the first command."""
    await start(dut)
    await frame(dut, bytes.fromhex("8c 10 00 00 00"))
    dut.rst_n.value = 0
    await Timer(100, unit="ns")
    assert int(dut.uo_out.value[3]) == 0
    dut.rst_n.value = 1
    await Timer(120, unit="ns")
    assert await frame(dut, bytes.fromhex("0c 00 00 00 00"), spikes=True) == bytes.fromhex("f0 00 00 00 00")
