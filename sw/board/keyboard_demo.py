"""Full-speed USB HID keyboard, DE10-Standard at 48 MHz.

    >>> import pico_fpga, keyboard_demo
    >>> keyboard_demo.run(pico_fpga.connect(clk_hz=48000000))

SW9 up selects SW0..4 (A..E). Start with all five down. Plug into a
powered hub only after "waiting for the computer". Use a short pair:
D+ on chip pad 3 (GPIO[13], header pin 16), D- on pad 2 (GPIO[12],
pin 15), each through 33 ohms near the FPGA. Pull D+ up to 3.3 V
through 1.5 kOhm. Common ground, VBUS disconnected. Unplug before
Ctrl-C. The 1209:0001 test IDs are for the bench only.
"""
import time

import programs
import witness
from mimic import regs as R
from mimic.drivers.usb_device import UsbDevice
from mimic.drivers.usb_keyboard import Keyboard, report

FILES = ("keyboard_demo.py", "programs.py", "pico_fpga.py", "witness.py", "mimic/host.py",
         "mimic/spi.py", "mimic/isa.py", "mimic/regs.py", "mimic/program.py",
         "mimic/drivers/usb_device.py", "mimic/drivers/usb_keyboard.py",
         "mimic/drivers/usb_reports.py")
PROGS = {"usb_token": programs.usb_token, "usb_data": programs.usb_data,
         "usb_in": programs.usb_in, "usb_hs": programs.usb_hs}


try:
    from time import ticks_ms, ticks_diff
except ImportError:                     # CPython on the model
    def ticks_ms():
        return int(time.monotonic() * 1000)

    def ticks_diff(a, b):
        return a - b


def hexs(data):
    return " ".join("%02x" % b for b in data)


def run(host, log=print, vid=0x1209, pid=0x0001, running=None):
    """Keep servicing control and IN 1. The test supplies a stop condition."""
    witness.files(FILES, log)
    host.clear()
    try:
        dev = UsbDevice(host, PROGS, dp=3, clk_hz=48000000, full_speed=True, interrupt_in=1)
        keys = Keyboard(dev, vid, pid)
        log("waiting for the computer")
        last = None
        reset = False
        previous = ticks_ms()
        now = 0
        while running is None or running():
            switches = (host.bus.read(R.PINS) >> 11) & 31
            tick = ticks_ms()
            now += ticks_diff(tick, previous)
            previous = tick
            event = keys.poll(switches, now)
            if event and event[0] == "RESET":
                if not reset:
                    log("bus reset")
                last = None
                reset = True
                continue
            reset = False
            if event and event[0] == "SETUP":
                log("request %s address %d" % (hexs(event[1]), dev.addr))
                if event[1][:2] == b"\x00\x09":
                    log("configuration %d address %d" % (keys.control.configuration, dev.addr))
            if keys.control.configuration == 1 and switches != last:
                log("switches %02x report %s" % (switches, hexs(report(switches))))
                last = switches
            elif not keys.control.configuration:
                last = None
    finally:
        host.bus.write(R.STREAM_RX, 0)     # release the interrupt endpoint's lookup port
        host.clear()
