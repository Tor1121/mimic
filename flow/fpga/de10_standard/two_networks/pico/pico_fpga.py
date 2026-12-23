"""Mimic on an FPGA board, driven by a stand-alone Raspberry Pi Pico
(MicroPython). For the DE10-Standard build in flow/fpga/de10_standard/.

Copy `sw/mimic/` (isa.py, regs.py, program.py, host.py, spi.py and drivers/)
and this directory to the Pico, then:

    >>> import pico_fpga, selftest
    >>> host = pico_fpga.connect()
    >>> selftest.run(host)

Ran on a DE10-Standard on December 8, 2026 (flow/fpga/de10_standard/README.md,
"On the board"). Keep the clock wire away from the data wires and use two
ground wires: on the first try the data's edges put spikes on the clock.

Wiring (Pico pin: FPGA header signal), all 3.3 V:

    GP17 (pin 22)  chip select   GPIO[0]
    GP18 (pin 24)  SCK           GPIO[1]
    GP19 (pin 25)  MOSI          GPIO[2]
    GP16 (pin 21)  MISO          GPIO[3]
    GND  (pin 23)  ground        a GND pin of the header

SCK must be no faster than an eighth of the chip's clock (24 MHz: 3 MHz).
"""
from machine import SPI, Pin

from mimic.host import Host
from mimic.spi import SpiBus


def connect(spi_hz=1000000, clk_hz=24000000):
    if spi_hz * 8 > clk_hz:
        raise ValueError("SCK must be no faster than clk / 8")
    csn = Pin(17, Pin.OUT, value=1)
    spi = SPI(0, baudrate=spi_hz, polarity=0, phase=0, sck=Pin(18), mosi=Pin(19), miso=Pin(16))

    def xfer(tx):
        rx = bytearray(len(tx))
        csn.value(0)
        spi.write_readinto(tx, rx)
        csn.value(1)
        return rx

    return Host(SpiBus(xfer))
