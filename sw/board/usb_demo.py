"""A low-speed USB device on a Mimic chip (or the FPGA build of it), from a
board running MicroPython:

    >>> import pico_fpga, usb_demo
    >>> host = pico_fpga.connect()
    >>> usb_demo.run(host)          # then plug the USB cable into a computer

The computer should list a device with vendor 0x1209, product 0x0001
(`lsusb` on Linux, Device Manager on Windows, System Information on a Mac).
It has one configuration with one interface of the vendor class and no
endpoints besides endpoint 0, so no driver will claim it; seeing it listed,
with its name, means reset, address and descriptors all worked.

NOT YET RUN ON HARDWARE. The same driver code enumerates against a modelled
computer in sw/tests/test_usb_device.py.

D+ is chip GPIO `dp`, D- the next one. D- needs 1.5 kOhm to 3.3 V.
"""
import time

import programs
from mimic.drivers.usb_device import Control, UsbDevice

DEVICE = bytes([18, 1, 0x10, 0x01, 0xFF, 0, 0, 8,      # USB 1.1, vendor class, 8-byte packets
                0x09, 0x12, 0x01, 0x00,                # vendor 0x1209 (pid.codes), product 0x0001 (its test number)
                0x00, 0x01, 1, 2, 0, 1])               # version 1.00, strings 1 and 2, one configuration
CONFIGURATION = bytes([9, 2, 18, 0, 1, 1, 0, 0x80, 50,     # one configuration, bus powered, 100 mA
                       9, 4, 0, 0, 0, 0xFF, 0, 0, 0])      # one interface, vendor class, no endpoints


def string(text):
    """A string descriptor: UTF-16, low byte first. (By hand: MicroPython's
    encode() knows only UTF-8.)"""
    raw = b"".join(bytes([ord(c) & 0xFF, ord(c) >> 8]) for c in text)
    return bytes([2 + len(raw), 3]) + raw


DESCRIPTORS = {(1, 0): DEVICE, (2, 0): CONFIGURATION,
               (3, 0): bytes([4, 3, 0x09, 0x04]),          # languages: English (US)
               (3, 1): string("Mimic"), (3, 2): string("protocol emulator")}

PROGS = {"usb_token": programs.usb_token, "usb_data": programs.usb_data,
         "usb_in": programs.usb_in, "usb_hs": programs.usb_hs}


def run(host, dp=2, clk_hz=24000000, log=print, seconds=None):
    dev = UsbDevice(host, PROGS, dp, clk_hz=clk_hz, addr=0)
    ep0 = Control(dev, DESCRIPTORS)
    log("waiting for the computer")
    end = None if seconds is None else time.time() + seconds
    while end is None or time.time() < end:
        event = ep0.poll()
        if event is not None:
            if event[0] == "SETUP":
                log("request", " ".join("%02x" % b for b in event[1]), "address", dev.addr)
            elif event[0] == "RESET":
                log("bus reset")
        time.sleep_ms(1)            # an end of packet is two bit times; this is far more
    return ep0
