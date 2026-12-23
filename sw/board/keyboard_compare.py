"""DE10-Standard keyboard comparison. See verif/usb_registered for the host train.

    import keyboard_compare
    keyboard_compare.run()
"""
from keyboard_demo import PROGS, ticks_ms, ticks_diff
from mimic import regs as R
from mimic.drivers.usb_device import UsbDevice
from mimic.drivers.usb_keyboard import Keyboard


class Probes:
    """Use the high byte of wLength as a tag and its low byte as the ID."""

    def __init__(self, count):
        self.seen = bytearray(count)
        self.duplicates = 0

    def record(self, setup):
        if setup[:6] != b"\x81\x06\x00\x22\x00\x00" or setup[7] != 1:
            return
        number = setup[6]
        if number < len(self.seen):
            self.duplicates += self.seen[number]
            self.seen[number] = 1

    def missing(self):
        return [i for i, seen in enumerate(self.seen) if not seen]


def trial(host, registered, count=32, log=print):
    name = "registered" if registered else "stock"
    probes = Probes(count)
    host.clear()
    try:
        dev = UsbDevice(host, PROGS, dp=3, clk_hz=48000000, full_speed=True,
                        interrupt_in=1, registered_input=registered)
        keys = Keyboard(dev, 0x1209, 1)
        log(name + " ready, connect the USB pair")
        start = ticks_ms()
        configured = None
        while True:
            now = ticks_diff(ticks_ms(), start)
            switches = (host.bus.read(R.PINS) >> 11) & 31
            event = keys.poll(switches, now)
            if configured is None:
                if keys.control.configuration == 1:
                    configured = now
                    log(name + " configured, send %d requests in 60 s" % count)
                elif now >= 60000:
                    log(name + " did not configure, no score")
                    return
            elif keys.control.configuration != 1:
                log(name + " lost configuration, no score")
                return
            elif now - configured >= 60000:
                break
            elif event and event[0] == "SETUP":
                probes.record(event[1])
        missing = probes.missing()
        log("%s planned=%d seen=%d missed=%d duplicates=%d" %
            (name, count, count - len(missing), len(missing), probes.duplicates))
        log("missing IDs %s" % missing)
    finally:
        host.bus.write(R.STREAM_RX, 0)
        host.clear()


def run():
    import pico_fpga
    host = pico_fpga.connect(clk_hz=48000000)
    for registered in (False, True):
        input("Disconnect the test USB cable, then press Enter ")
        trial(host, registered)
    print("Disconnect the test USB cable")
