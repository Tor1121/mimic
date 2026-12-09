"""Switches and lights for a computer, over USB, with no driver to write.

The USB device of usb_device.py has endpoint 0 only, which every device
has and every host can talk to with *control requests*. Two requests of
our own make it useful: one reads the board's switches, one sets its
lights. A program on the computer sends them with a USB library; there is
nothing to install on the device's side.

`Panel` is those two requests. `WinUsb` is what Windows needs before it
lets a program near a device of an unknown kind: three small tables (the
"Microsoft OS descriptors", version 1.0) that say "the driver you already
have, WinUSB, will do". Linux and macOS need neither.

Both are for `usb_device.Control(..., vendor=...)`; `requests()` puts
several such handlers behind one."""
import struct

from .. import regs as R


def utf16(text):
    """UTF-16, low byte first. (By hand: MicroPython's encode() knows only UTF-8.)"""
    return b"".join(bytes([ord(c) & 0xFF, ord(c) >> 8]) for c in text)


def requests(*handlers):
    """One handler out of several: the first that knows the request answers."""
    def vendor(kind, request, value, index, length):
        for h in handlers:
            answer = h(kind, request, value, index, length)
            if answer is not None:
                return answer
        return None
    return vendor


class Panel:
    """Five switches and five lights on the chip's own pads.

    Switch i is input pad `switches[i]`; the host reads all pads in the
    PINS register. Light i is output pad `lights[i]`. No state machine is
    left to drive it (the USB device uses all four), and none is needed:
    an output pad nobody writes drives 0, and its bit in PAD_OUT_INV turns
    that into 1.

    The requests (first byte 0xC0 to read, 0x40 to write; "vendor, to the
    device"):
        READ  = 1   two bytes back: the switches, the lights as last set
        WRITE = 2   the lights are the low bits of the request's value"""
    READ, WRITE = 1, 2

    def __init__(self, host, switches=(11, 12, 13, 14, 15), lights=(9, 12, 13, 14, 15), log=None):
        self.host, self.switch_pads, self.light_pads, self.log = host, switches, lights, log
        self.set_lights(0)

    def switches(self):
        pins = self.host.bus.read(R.PINS)
        return sum(((pins >> pad) & 1) << i for i, pad in enumerate(self.switch_pads))

    def set_lights(self, value):
        mask = sum(1 << pad for pad in self.light_pads)
        on = sum(1 << pad for i, pad in enumerate(self.light_pads) if (value >> i) & 1)
        was = self.host.bus.read(R.PAD_OUT_INV)
        self.host.bus.write(R.PAD_OUT_INV, (was & ~mask) | on)
        self.lights = value & ((1 << len(self.light_pads)) - 1)

    def __call__(self, kind, request, value, index, length):
        if (kind, request) == (0xC0, self.READ):
            answer = bytes([self.switches(), self.lights])
            if self.log:
                self.log("the computer reads the switches:", "{:05b}".format(answer[0]))
            return answer
        if (kind, request) == (0x40, self.WRITE):
            self.set_lights(value)
            if self.log:
                self.log("the computer sets the lights:", "{:05b}".format(self.lights))
            return b""
        return None


class WinUsb:
    """The Microsoft OS descriptors, version 1.0, for a device with one
    interface that wants the WinUSB driver.

    Windows asks a new device for string 0xEE. If the answer is "MSFT100"
    and a request number, it uses that number for two more requests: the
    "compatible ID" (answer: WINUSB) and the "properties" (answer: a GUID,
    a 128-bit name under which a program then finds the device). Windows
    asks only devices that say they follow USB 2.0 or later: the device
    descriptor must give 2.00, at any speed."""
    def __init__(self, guid, code=0x20):
        """guid: "{xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx}". code: the request
        number Windows is told to use; any that the device does not use
        for something else."""
        self.code = code
        self.string = bytes([18, 3]) + utf16("MSFT100") + bytes([code, 0])
        self.compatible = (struct.pack("<IHHB", 40, 0x0100, 4, 1) + bytes(7)       # header: one section
                           + bytes([0, 1]) + b"WINUSB\0\0" + bytes(8) + bytes(6))   # interface 0: WINUSB
        name, data = utf16("DeviceInterfaceGUIDs\0"), utf16(guid + "\0\0")          # a list of strings with one entry
        section = struct.pack("<IH", 7, len(name)) + name + struct.pack("<I", len(data)) + data
        section = struct.pack("<I", 4 + len(section)) + section
        self.properties = struct.pack("<IHHH", 10 + len(section), 0x0100, 5, 1) + section
        self.descriptors = {(3, 0xEE): self.string}

    def __call__(self, kind, request, value, index, length):
        if request != self.code:
            return None
        if kind == 0xC0 and index == 4:
            return self.compatible
        if kind in (0xC0, 0xC1) and index == 5:
            return self.properties
        return None
