"""48 MHz revision. Run the Pico scripts unchanged through the header."""
import cocotb
from cocotb.triggers import RisingEdge
from cocotb.utils import get_sim_time

from bench_peers import I2C, OneWire, check_printout, computer
import test_wrapper as wrapper
from test_wrapper import bridge, resume


async def power_up(dut):
    wrapper.HALF_NS = 84                   # just under 6 MHz on the 48 MHz build
    board, _, host, clk = await wrapper.power_up(dut)
    start = get_sim_time("ps")
    await RisingEdge(clk)
    assert get_sim_time("ps") - start == 20834
    return board, host, clk


def transcript(dut, script, lines):
    body = [s for s in lines if not s.startswith("sha256 ")]
    for line in body:
        dut._log.info(line)
    check_printout(script, body)


@cocotb.test()
async def internal_checks(dut):
    import experiment_demo
    _, host, _ = await power_up(dut)
    lines = []
    assert await bridge(lambda: experiment_demo.run(host, lines.append))(), lines
    transcript(dut, experiment_demo, lines)


@cocotb.test()
async def shared_wire_and_stretch(dut):
    """Scale only the slow 1-Wire slots to one clock per microsecond."""
    from cocotb.triggers import ClockCycles
    import parts_demo
    board, host, clk = await power_up(dut)
    pads = (0, 4, 5)
    for pad in pads:
        board.resistor(10 + pad, 1)

    async def hold(low, ticks):
        for pad in pads:
            bit = 1 << (10 + pad)
            if low & (1 << pad):
                board.out(10 + pad, 0)
            else:
                board.drive_en &= ~bit
                board._put()
        await ClockCycles(clk, ticks)
        levels = 0
        for pad in pads:
            level = board.read(10 + pad)
            assert level is not None, "floating wire or contention"
            levels |= level << pad
        return levels

    lines = []
    wire, i2c = OneWire(resume(hold), 1), I2C(resume(hold))
    assert await bridge(lambda: parts_demo.run(host, lines.append, wire=lambda: wire,
                                               i2c=lambda: i2c, clk_hz=1000000))(), lines
    transcript(dut, parts_demo, lines)


@cocotb.test()
async def full_speed_keyboard(dut):
    import keyboard_demo
    board, host, clk = await power_up(dut)
    lines = []

    def switches(mask):
        dut.SW.value = (1 << 9) | mask
    switches(0)
    pc = computer(switches)
    board.resistor(12, 0)                     # D-
    board.resistor(13, 1)                     # D+ pull-up

    async def cable():
        while not pc.done:
            await RisingEdge(clk)
            if not lines or lines[-1].startswith("sha256"):
                continue
            oe = int(dut.u_dut.uio_oe.value)
            assert oe in (0, 12)
            sample = (board.read(12), board.read(13)) if oe else None
            dm, dp = pc.clock(sample)
            if oe:
                assert (dm, dp) == (0, 1)
            board.resistor(12, dm)
            board.resistor(13, dp)
    task = cocotb.start_soon(cable())

    def running():
        return not pc.done and pc.n < 500000

    await bridge(lambda: keyboard_demo.run(host, lines.append, running=running))()
    assert pc.done and not pc.babble, lines
    await task
    transcript(dut, keyboard_demo, lines)
    assert 2 <= min(pc.turnaround) <= max(pc.turnaround) <= 7.5
