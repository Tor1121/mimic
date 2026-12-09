"""The computer's side of the USB demonstration: read the board's switches
and set its lights through a Mimic chip that is a USB device.

    python usb_panel.py              follow the switches: each light shows its switch
    python usb_panel.py read         print the switches and the lights once
    python usb_panel.py set 21       set the lights (a number; 0b10101 also works)
    python usb_panel.py count        count upwards on the lights

Needs the library pyusb (`pip install pyusb libusb-package`; the second
brings the libusb the first one calls, which Windows does not have).

Where the switches and lights are:

    DE10-Standard (the FPGA version)   SW9 up, then SW0 to SW4; LEDR5 to LEDR9
    anywhere else                      chip inputs GPIO11 to GPIO15; chip outputs
                                       GPIO9 and GPIO12 to GPIO15

Every step is a control request on endpoint 0, the one channel every USB
device has. The chip's four state machines answer each packet within USB's
time limit by themselves; what the answer says comes from the script on the
Pico (sw/board/usb_demo.py), which has to be running.

On Linux a plain user may not open a USB device: run it with sudo, or add a
udev rule for vendor 1209, product 0001. On Windows the device asks for
the WinUSB driver by itself; if Device Manager still shows it without a
driver, Zadig (https://zadig.akeo.ie) installs WinUSB for it by hand."""
import sys
import time

VENDOR, PRODUCT = 0x1209, 0x0001
READ, WRITE = 1, 2              # the device's two requests (sw/mimic/drivers/usb_panel.py)
TO_HOST, TO_DEVICE = 0xC0, 0x40  # "vendor request, for the device as a whole", in each direction


class Panel:
    """transfer(kind, request, value, index, length) does one control
    request and returns the bytes that came back: pyusb's `ctrl_transfer`,
    or anything else that carries a request to the device."""

    def __init__(self, transfer):
        self.transfer = transfer

    def read(self):
        """(switches, lights): bit i of each is switch i, light i."""
        answer = bytes(self.transfer(TO_HOST, READ, 0, 0, 2))
        if len(answer) != 2:
            raise OSError("the device answered %d bytes, not 2" % len(answer))
        return answer[0], answer[1]

    def switches(self):
        return self.read()[0]

    def lights(self):
        return self.read()[1]

    def set_lights(self, value):
        self.transfer(TO_DEVICE, WRITE, value & 0x1F, 0, 0)


def follow(panel, rounds=None, pause=0.1, say=print, sleep=time.sleep):
    """Each light shows its switch, by way of the computer: switch, chip,
    USB, this loop, USB, chip, light. Says so whenever the switches change."""
    was = None
    while rounds is None or rounds > 0:
        now = panel.switches()
        if now != was:
            panel.set_lights(now)
            say("switches {:05b} -> lights {:05b}".format(now, panel.lights()))
            was = now
        sleep(pause)
        rounds = None if rounds is None else rounds - 1


def count(panel, rounds=None, pause=0.25, say=print, sleep=time.sleep):
    n = 0
    while rounds is None or rounds > 0:
        panel.set_lights(n)
        say("lights {:05b}".format(n & 0x1F))
        n += 1
        sleep(pause)
        rounds = None if rounds is None else rounds - 1


def open_device():
    """The device, through pyusb: a function for `Panel`."""
    try:
        import usb.core
    except ImportError:
        raise SystemExit("pyusb is not installed: pip install pyusb libusb-package")
    try:
        import libusb_package                   # brings its own libusb: what Windows needs
        dev = libusb_package.find(idVendor=VENDOR, idProduct=PRODUCT)
    except ImportError:
        dev = usb.core.find(idVendor=VENDOR, idProduct=PRODUCT)
    if dev is None:
        raise SystemExit("no device %04x:%04x: is the cable in, and usb_demo.run() going on the Pico?" % (VENDOR, PRODUCT))

    def transfer(kind, request, value, index, length):
        if kind & 0x80:
            return bytes(dev.ctrl_transfer(kind, request, value, index, length, timeout=2000))
        dev.ctrl_transfer(kind, request, value, index, None, timeout=2000)
        return b""
    return transfer


def main(argv, panel=None, say=print):
    what = argv[0] if argv else "follow"
    if what not in ("follow", "read", "set", "count") or (what == "set") != (len(argv) == 2):
        say(__doc__)
        return 2
    panel = panel or Panel(open_device())
    if what == "read":
        say("switches {:05b}  lights {:05b}".format(*panel.read()))
    elif what == "set":
        panel.set_lights(int(argv[1], 0))
        say("lights {:05b}".format(panel.lights()))
    else:
        try:
            (follow if what == "follow" else count)(panel, say=say)
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
