"""One bit after a short marker. Which half clock ends the frame?"""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer

from mimic import isa
from mimic.host import Host, ModelBus, SMConfig
from mimic.model import Mimic
from mimic.spi import SpiBus


# Shift every edge after the first one. The second midpoint then arrives
# at q=0 (nominal), q=2 (late) or q=7 (early). Try both sampling edges.
# Each tuple gives the expected inclusive high interval on output 4.
WINDOWS = (
    (0, (), ((30, 39), (31, 39))),
    (2, ("late",), ((31, 39), (32, 40))),
    (-1, ("early",), ((30, 38), (30, 39))),
)


def setup(host):
    # Keep the original 40 MHz setting. Never write the new register.
    host.load_program([isa.encode_mov(isa.MOVD_PINS, isa.MOV_OP_NONE, isa.SRC_PINS)], sm=0)
    host.sm_init(0, SMConfig().set_in_pins(27).set_out_pins(12, 1).set_wrap(0, 0))
    host.coder_config(manchester=True, pair=6)
    host.set_enabled(1)


def vectors():
    model = Mimic()
    setup(Host(ModelBus(model)))
    for _ in range(32):
        model.step()
    for delay, correction, intervals in WINDOWS:
        for phase, (first, last) in enumerate(intervals):
            edges = {phase, *(phase + delay + i for i in (8, 16, 24, 32, 40, 48, 52, 56, 64))}
            level = 0
            events = []
            for half in range(0, 128, 2):
                mid = level ^ (half in edges)
                level = mid ^ (half + 1 in edges)
                model.step(level << 6, mid=mid << 6)
                events.extend(model.mrx_did)
                clock = half // 2
                frame = int(first <= clock <= last)
                assert ((model.pads_out >> 12) & 1) == frame
                yield delay, phase, clock, mid, level, frame
            assert events == [*correction, "start", "bit", "end"]
            assert level == 0


async def transfer(dut, tx):
    dut.ui_in.value = 0
    await ClockCycles(dut.clk, 5)
    for octet in tx:
        for i in reversed(range(8)):
            value = ((octet >> i) & 1) << 2
            dut.ui_in.value = value
            await ClockCycles(dut.clk, 5)
            dut.ui_in.value = value | 2
            await ClockCycles(dut.clk, 5)
    dut.ui_in.value = 0
    await ClockCycles(dut.clk, 5)
    dut.ui_in.value = 1
    await ClockCycles(dut.clk, 8)


@cocotb.test()
async def half_clock_correction(dut):
    expected = list(vectors())
    assert len(expected) == 384
    commands = []

    def collect(tx):
        assert tx[0] & 128
        commands.append(tx)
        return bytes(len(tx))

    setup(Host(SpiBus(collect)))
    dut.rst_n.value = 0
    dut.ena.value = 1
    dut.ui_in.value = 1
    dut.uio_in.value = 0
    cocotb.start_soon(Clock(dut.clk, 25, unit="ns").start())
    await ClockCycles(dut.clk, 8)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 12)
    for tx in commands:
        await transfer(dut, tx)
    await ClockCycles(dut.clk, 32)
    for delay, phase, clock, mid, level, frame in expected:
        await Timer(1, unit="ns")
        dut.uio_in.value = mid << 6
        await FallingEdge(dut.clk)
        await Timer(1, unit="ns")
        dut.uio_in.value = level << 6
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        seen = int(dut.uo_out.value[4])
        assert seen == frame, f"delay {delay} phase {phase} clock {clock} output 4 gave {seen} expected {frame}"
