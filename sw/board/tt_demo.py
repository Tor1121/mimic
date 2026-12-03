"""Mimic on the Tiny Tapeout demo board: run on the board's RP2 (MicroPython,
with the Tiny Tapeout SDK that the board ships with).

Copy `sw/mimic/` (isa.py, regs.py, program.py, host.py, spi.py and drivers/;
asm.py, model.py, sim.py and peers.py are for the PC and not needed) and this
directory to the board, then:

    >>> import tt_demo, selftest
    >>> tt, host = tt_demo.connect()
    >>> selftest.run(host)

NOT YET RUN ON HARDWARE: there is no chip until the shuttle returns. What has
been checked: the SPI framing (`mimic.spi.SpiBus`) is the code the whole-chip
simulations use on the RTL and on the gate-level netlist, and `selftest.py`
has been run under MicroPython against a recording of the reference model
(sw/tests/test_board.py). What has not: the few lines below that touch the
SDK and `machine`.

Pins (docs/info.md): chip select ui_in[0], SCK ui_in[1], MOSI ui_in[2],
MISO uo_out[3]. SCK must be no faster than a eighth of the project clock.
"""
import machine

from ttboard.demoboard import DemoBoard
from ttboard.mode import RPMode

from mimic.host import Host
from mimic.spi import SpiBus


def connect(clk_hz=10000000, spi_hz=500000):
    if spi_hz * 8 > clk_hz:
        raise ValueError("SCK must be no faster than clk / 8")
    tt = DemoBoard.get()
    tt.shuttle.tt_um_tor1121_mimic.enable()
    tt.mode = RPMode.ASIC_RP_CONTROL          # the RP2 drives ui_in and reads uo_out
    tt.ui_in.value = 1                        # chip select idles high
    tt.clock_project_PWM(clk_hz)
    tt.reset_project(True)
    tt.reset_project(False)

    csn = tt.pins.ui_in0.raw_pin
    spi = machine.SoftSPI(baudrate=spi_hz, polarity=0, phase=0,
                          sck=tt.pins.ui_in1.raw_pin, mosi=tt.pins.ui_in2.raw_pin,
                          miso=tt.pins.uo_out3.raw_pin)

    def xfer(tx):
        rx = bytearray(len(tx))
        csn.value(0)
        spi.write_readinto(tx, rx)
        csn.value(1)
        return rx

    return tt, Host(SpiBus(xfer))
