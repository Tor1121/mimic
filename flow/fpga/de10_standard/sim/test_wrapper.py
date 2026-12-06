# SPDX-License-Identifier: Apache-2.0
"""The DE10-Standard wrapper, tried in simulation before anybody has the
board on a desk.

What is real here: de10_mimic.v with the chip's Verilog inside it; the pin
numbers of the header as the README gives them; the SPI framing a Pico
would use (sw/board/pico_fpga.py does the same with its SPI peripheral); and
the two scripts a Pico would run, sw/board/selftest.py and
sw/board/usb_demo.py, unchanged.

What is not: the PLL (a stand-in that makes 24 MHz), Quartus, the FPGA's
pins as electrical things, the Pico, and the computer at the other end of
the USB cable, which is the modelled host of sw/mimic/peers_usb.py.

So this finds a wrong pin, a wrong polarity, a pad that is never released
or a script that does not fit the wrapper. It says nothing about timing or
about what Quartus makes of the files.
"""
import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, Timer

try:                                 # cocotb 2.0
    from cocotb import bridge, resume
except ImportError:                  # cocotb 2.1 and later
    from cocotb.task import bridge, resume

from mimic import peers_usb
from mimic.host import Host
from mimic.spi import SpiBus

# header signals, by their GPIO[...] numbers (README, "The header")
CSN, SCK, MOSI, MISO = 0, 1, 2, 3
PAD0 = 10                            # chip GPIO k is GPIO[10 + k]
DP, DM, ATTACH = 2, 3, 6             # chip GPIOs of the USB demo: D+, D-, and the pad that feeds the pull-up
HALF_NS = 168                        # SCK at clk / 8, the fastest the README allows


class Board:
    def __init__(self, dut):
        self.dut = dut
        self.drive = self.drive_en = self.pull = self.pull_en = 0

    def _put(self):
        d = self.dut
        d.drive.value, d.drive_en.value = self.drive, self.drive_en
        d.pull.value, d.pull_en.value = self.pull, self.pull_en

    def out(self, pin, level):
        """Something outside drives this header pin."""
        self.drive = (self.drive & ~(1 << pin)) | (level << pin)
        self.drive_en |= 1 << pin
        self._put()

    def resistor(self, pin, level):
        """A resistor from this header pin to a level (None: taken away)."""
        self.pull_en = (self.pull_en & ~(1 << pin)) | ((level is not None) << pin)
        self.pull = (self.pull & ~(1 << pin)) | ((level or 0) << pin)
        self._put()

    def read(self, pin):
        """The level on a header pin: 0, 1, or None if nothing drives or pulls it."""
        c = str(self.dut.GPIO.value)[35 - pin]
        return {"0": 0, "1": 1}.get(c)

    async def xfer(self, tx):
        """One SPI transfer, mode 0, most significant bit first, as the Pico does it."""
        rx = bytearray()
        self.out(CSN, 0)
        await Timer(HALF_NS, unit="ns")
        for byte in tx:
            got = 0
            for bit in range(7, -1, -1):
                self.out(MOSI, (byte >> bit) & 1)
                await Timer(HALF_NS, unit="ns")
                self.out(SCK, 1)
                got = (got << 1) | (self.read(MISO) or 0)
                await Timer(HALF_NS, unit="ns")
                self.out(SCK, 0)
            rx.append(got)
        await Timer(HALF_NS, unit="ns")
        self.out(CSN, 1)
        await Timer(2 * HALF_NS, unit="ns")
        return bytes(rx)


async def power_up(dut):
    board = Board(dut)
    board.out(CSN, 1)
    board.out(SCK, 0)
    board.out(MOSI, 0)
    dut.KEY.value = 0b1110                       # KEY0 held down
    await Timer(2000, unit="ns")
    dut.KEY.value = 0b1111
    clk = dut.u_dut.clk
    await ClockCycles(clk, 10)
    assert str(dut.LEDR.value)[9 - 0] == "1", "LEDR0: the PLL should be locked"
    assert str(dut.LEDR.value)[9 - 2] == "1", "LEDR2: the chip should be out of reset"

    async def idle(n):
        await ClockCycles(clk, n)
    wait = resume(idle)
    bus = SpiBus(resume(board.xfer), lambda n: wait(n))
    return board, bus, Host(bus), clk


@cocotb.test()
async def selftest_through_the_header(dut):
    """sw/board/selftest.py, as it is, over the four SPI pins of the header:
    identity register, program memories written and read back, and bytes
    from a UART transmitter to a UART receiver through the loopback."""
    import selftest
    board, bus, host, clk = await power_up(dut)
    lines = []
    ok = await bridge(lambda: selftest.run(host, log=lambda *a: lines.append(" ".join(map(str, a)))))()
    for line in lines:
        dut._log.info("selftest: " + line)
    assert ok is True, lines
    assert "4 state machines" in lines[0], lines


@cocotb.test()
async def usb_demo_meets_a_computer(dut):
    """sw/board/usb_demo.py, as it is, with the pull-up resistor on chip
    GPIO6 (`attach=6`, "The pull-up on a pad" in the README). A modelled
    computer on header pins GPIO[12] and GPIO[13] waits for the pull-up,
    then does what a computer does with a new device: reset, descriptors, a
    new address, a configuration. It must get this device's descriptors."""
    import usb_demo
    board, bus, host, clk = await power_up(dut)
    seen = []
    # (resets of 600 bit times: far shorter than a real one, 15,000, but longer than this
    # driver takes for one round, so that it must notice both)
    usb = peers_usb.Host(peers_usb.enumerate_device(seen, 0x2C, reset_bits=600, tries=400), 16 * 1.0025)
    state = {"plugged": False, "floated": False}

    async def cable():
        """D+ and D- outside the FPGA: the computer's two 15 kOhm resistors to
        ground, the device's 1.5 kOhm from D- to the attach pad, and the
        computer's driver. A resistor loses against the FPGA's driver, and
        so does the computer's driver in this model, which is all right
        because the two never drive at once."""
        while True:
            await RisingEdge(clk)
            oe = int(dut.u_dut.uio_oe.value)
            supply = board.read(PAD0 + ATTACH)                       # the far end of the 1.5 kOhm resistor
            if supply is None:
                state["floated"] = True
            if supply == 1 and state["floated"]:
                state["plugged"] = True                              # D- has gone high: a low-speed device is there
            p, m = 0, 1 if supply == 1 else 0                        # nobody driving: the resistors decide
            if state["plugged"]:
                driven = (oe >> DP) & 3
                dev = (board.read(PAD0 + DP) or 0, board.read(PAD0 + DM) or 0) if driven else None
                p, m = usb.clock(dev)
            board.resistor(PAD0 + DP, p)
            board.resistor(PAD0 + DM, m)
    cocotb.start_soon(cable())

    class Done(Exception):
        pass

    def sleep_ms(ms):                    # the script's sleep, in simulated time: 300 clocks for its millisecond
        bus.idle(300 if ms == 1 else 2000)
        if usb.done:
            raise Done

    log = []

    def body():
        usb_demo._sleep_ms = sleep_ms
        try:
            usb_demo.run(host, attach=ATTACH, log=lambda *a: log.append(" ".join(map(str, a))))
        except Done:
            pass
    await bridge(body)()
    for line in log:
        dut._log.info("usb_demo: " + line)
    for step, result in seen:
        dut._log.info("computer: %s: %s" % (step, result.hex() if isinstance(result, bytes) else result))
    assert state["floated"], "the attach pad was never let go"
    assert usb.done, seen
    lang, name = bytes([4, 3, 0x09, 0x04]), usb_demo.string("Mimic")
    assert seen == [
        ("device, first packet", usb_demo.DEVICE[:8]),
        ("set address", b""),
        ("device, two packets", usb_demo.DEVICE[:16]),
        ("device", usb_demo.DEVICE),
        ("configuration, 9 bytes", usb_demo.CONFIGURATION[:9]),
        ("configuration", usb_demo.CONFIGURATION),
        ("string 0", lang),
        ("string 1", name),
        ("device qualifier", "STALL"),
        ("set feature", "STALL"),
        ("set configuration", b""),
        ("get configuration", b"\x01"),
    ], seen
    assert all(2.0 <= t <= 6.5 for t in usb.turnaround), usb.turnaround
    assert log[0] == "waiting for the computer", log
    assert log.count("bus reset") == 2 and log.index("bus reset") == 1, log
