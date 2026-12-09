"""A low-speed USB device on a Mimic chip (or the FPGA build of it), from a
board running MicroPython:

    >>> import pico_fpga, usb_demo
    >>> host = pico_fpga.connect()
    >>> usb_demo.run(host)          # then plug the USB cable into a computer

The computer should list a device with vendor 0x1209, product 0x0001
(`lsusb` on Linux, Device Manager on Windows, System Information on a Mac).
It has one configuration with one interface of the vendor class and no
endpoints besides endpoint 0; seeing it listed, with its name, means reset,
address and descriptors all worked.

It also does something. Two requests of its own on endpoint 0 read five
switches (chip inputs GPIO11 to 15) and set five lights (chip outputs
GPIO9 and GPIO12 to 15); `sw/pc/usb_panel.py` is the program for the
computer's side. On Windows the device asks for the WinUSB driver by
itself (mimic/drivers/usb_panel.py says how), so nothing has to be
installed there but the Python library.

Ran on a DE10-Standard with a Windows laptop on December 8, 2026
(flow/fpga/de10_standard/README.md, "On the board"). The same driver code
enumerates against a modelled computer, and answers the same requests, in
sw/tests/test_usb_device.py and sw/tests/test_usb_panel.py.

D+ is chip GPIO `dp`, D- the next one. D- needs 1.5 kOhm to 3.3 V: that
resistor is how a low-speed device says "I am here". Wired to 3.3 V it says
so from the moment the cable is in, also before this script has set the
chip up, so plug the cable in afterwards. Or wire the resistor to a spare
bidirectional pad of the chip and name that pad as `attach`: the script
then switches the pad on (3.3 V) when the chip is ready, and off and on
again each time it is started, which the computer takes for unplugging and
plugging in.
"""
import time

import programs
from mimic import regs as R
from mimic.drivers.usb_device import Control, UsbDevice
from mimic.drivers.usb_panel import Panel, WinUsb, requests

# USB 2.0 is what the descriptor claims, at low speed, which USB 2.0 allows:
# Windows asks only such devices which driver they would like.
DEVICE = bytes([18, 1, 0x00, 0x02, 0xFF, 0, 0, 8,      # USB 2.0, vendor class, 8-byte packets
                0x09, 0x12, 0x01, 0x00,                # vendor 0x1209 (pid.codes), product 0x0001 (its test number)
                0x00, 0x02, 1, 2, 0, 1])               # version 2.00, strings 1 and 2, one configuration
GUID = "{c2598bf0-5fb1-459a-826d-3b2813119985}"        # the name under which a program on Windows finds the device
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

_sleep_ms = getattr(time, "sleep_ms", None) or (lambda ms: time.sleep(ms / 1000))    # MicroPython, or not

PROGS = {"usb_token": programs.usb_token, "usb_data": programs.usb_data,
         "usb_in": programs.usb_in, "usb_hs": programs.usb_hs}


def pull_up(host, pad, on):
    """Make a bidirectional pad that no state machine drives a 3.3 V supply
    for the pull-up resistor (on), or let it float (off). An idle pad is an
    input at level 0; inverting both its output enable and its level makes
    it drive 1."""
    for reg in (R.PAD_OUT_INV, R.PAD_OE_INV):
        was = host.bus.read(reg)
        host.bus.write(reg, was | (1 << pad) if on else was & ~(1 << pad))


def run(host, dp=2, clk_hz=24000000, log=print, seconds=None, attach=None):
    host.clear()                    # whatever ran before this (the pull-up pad is let go with it)
    if attach is not None:
        pull_up(host, attach, False)
        _sleep_ms(300)              # long enough for the computer to see the device gone
    dev = UsbDevice(host, PROGS, dp, clk_hz=clk_hz, addr=0)
    winusb = WinUsb(GUID)
    descriptors = dict(DESCRIPTORS)
    descriptors.update(winusb.descriptors)
    ep0 = Control(dev, descriptors, vendor=requests(winusb, Panel(host, log=log)))
    if attach is not None:
        pull_up(host, attach, True)
    log("waiting for the computer")
    end = None if seconds is None else time.time() + seconds
    last = None
    while end is None or time.time() < end:
        event = ep0.poll()
        if event is not None:
            if event[0] == "SETUP" and not event[1][0] & 0x60:       # (the panel says what its own requests did)
                log("request", " ".join("%02x" % b for b in event[1]), "address", dev.addr)
            elif event[0] == "RESET" and last != "RESET":       # a reset lasts for many polls: say it once
                log("bus reset")
            last = event[0]
        _sleep_ms(1)                # an end of packet is two bit times; this is far more
    return ep0
