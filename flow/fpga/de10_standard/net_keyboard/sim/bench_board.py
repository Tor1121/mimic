# SPDX-License-Identifier: Apache-2.0
"""net_keyboard.v with the chip's Verilog inside, tried through the header's pins
(cocotb, Icarus Verilog; `make` in this directory). The Pico's script runs
as it is, over SPI. Then SW8 goes up, the Pico's four wires are left
floating, and the typing follows."""
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time

import test_wrapper as wrapper
from mimic.asm import assemble_one
from mimic.host import SMConfig
from test_bench_session import Session
from test_wrapper import bridge
from type_over_ethernet import strokes

CSN, SCK, MOSI, MISO, DM, DP, TDP, TDN, RD = 0, 1, 2, 3, 12, 13, 14, 15, 16


HOLD = """
.program hold
    set pindirs, 3
    set pins, 2
stay:
    jmp stay
"""


def hold_pair(host):
    """Machine 0 drives pads 4 and 5 to (0, 1) and stays there."""
    program = assemble_one(HOLD)
    host.load_program(program, 0)
    host.sm_init(0, SMConfig.for_program(program).set_set_pins(4, 2))
    host.set_enabled(1)


class Pins:
    """What the laptop looks at, taken from the board instead of the model."""
    def __init__(self, dut, board):
        self.dut, self.board, self.model = dut, board, self

    @property
    def pads_oe(self):
        return int(self.dut.u_dut.uio_oe.value)

    @property
    def pads_out(self):
        return (self.board.read(DM) or 0) << 2 | (self.board.read(DP) or 0) << 3


async def power_up(dut):
    wrapper.HALF_NS = 84                                # just under 6 MHz
    dut.SW.value = 0                                    # the test before may have left SW8 up
    return await wrapper.power_up(dut)


def led(dut, k):
    return str(dut.LEDR.value)[9 - k]


@cocotb.test()
async def the_session_on_the_header(dut):
    import net_keyboard
    board, _, host, clk = await power_up(dut)
    s = Session(strokes("Hi 1"), first=(1,), second=(2,), lose_ack=(6,), interval=130000)
    s.switched = 0, 0                                   # not measured here
    s.laptop.attach(Pins(dut, board))
    for pin, level in ((DM, 0), (DP, 1), (RD, 0)):
        board.resistor(pin, level)
    seen = {"pulses": 0}

    def wires(value, pins):
        for pin, bit in pins:
            board.pull = board.pull & ~(1 << pin) | (value >> bit & 1) << pin
        board._put()

    async def cable():
        """The receiver looks at its pad on both edges of the clock."""
        while s.phase != "done":
            await RisingEdge(clk)
            seen["pulses"] += board.read(TDP) == 1
            assert board.read(TDN) == 0
            value = s.laptop.pads()
            if s.laptop.n % 50000 == 0:
                dut._log.info("%d clocks, %s, %d reports", s.laptop.n, s.phase, len(s.got))
            wires(value, ((DM, 2), (DP, 3)))
            await Timer(2, unit="ns")
            wires(s.laptop.mid(), ((RD, 6),))
            await FallingEdge(clk)
            await Timer(2, unit="ns")
            wires(s.laptop.end(), ((RD, 6),))
    task = cocotb.start_soon(cable())

    def log(line):
        dut._log.info(line)
        s.log(line)
    flow, address = await bridge(lambda: net_keyboard.run(host, log, clock=lambda: s.laptop.n // 24))()

    dut.SW.value = 1 << 8                               # no host from here on
    await ClockCycles(clk, 4)
    for pin in (CSN, SCK, MOSI):
        board.out(pin, 0)                               # the worst the wires can do: "selected"
    await ClockCycles(clk, 200)
    board.drive_en &= ~7                                # unplugged
    board._put()
    await ClockCycles(clk, 200)
    assert board.read(MISO) is None and board.read(CSN) is None
    assert led(dut, 8) == "1" and led(dut, 4) == "0"
    s.phase = "alone"
    while s.phase != "stop it":
        await ClockCycles(clk, 200)
        assert led(dut, 4) == "0", "chip select reached the chip"
    assert led(dut, 3) == "1"
    assert s.check() == "Hi 1"
    dut.KEY.value = 0b1110                              # KEY0 pressed and let go: the chip has forgotten
    await ClockCycles(clk, 200)
    dut.KEY.value = 0b1111
    await ClockCycles(clk, 200)
    s.phase = "stopped"
    await task
    dut._log.info("link pulses during the session: %d clocks high", seen["pulses"])


@cocotb.test()
async def link_pulses_only_while_the_chip_is_quiet(dut):
    board, bus, host, clk = await power_up(dut)
    dut.u_dut.gap.value = 767000
    while board.read(TDP) != 1:
        await RisingEdge(dut.u_dut.pulse)
        await Timer(1, unit="ns")
    start = get_sim_time("ns")
    assert board.read(TDN) == 0
    await FallingEdge(dut.u_dut.pulse)
    await Timer(1, unit="ns")
    assert 95 <= get_sim_time("ns") - start <= 115 and board.read(TDP) == 0
    assert led(dut, 9) == "1"
    # One machine sets the pair as an Ethernet sender would. No pulse may reach the wires.
    await bridge(lambda: hold_pair(host))()
    await ClockCycles(clk, 50)
    assert led(dut, 9) == "0" and (board.read(TDP), board.read(TDN)) == (0, 1)
    dut.u_dut.gap.value = 767990
    for _ in range(60):
        await RisingEdge(clk)
        assert (board.read(TDP), board.read(TDN)) == (0, 1)
