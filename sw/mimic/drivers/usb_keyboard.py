"""Five debounced switches as a full-speed USB HID keyboard.

    dev = UsbDevice(host, programs, dp=5, clk_hz=48000000,
                    full_speed=True, interrupt_in=1)
    keys = Keyboard(dev, vid, pid)     # use the board's IDs
    # Repeatedly, including during enumeration
    keys.poll(switches, now_ms)

Switches 0..4 hold down A..E. Retain up to 16 sampled changes behind
the report on the wire. On overflow keep the latest level in the last
slot and count the dropped transitions. A pulse between polls is invisible. As in InterruptIn, there is no retry
on lost ACK. Report protocol only, with no LEDs or boot interface.
"""
import struct

from .usb_device import Control

MAX_CHANGES = 16


# Generic Desktop / Keyboard. Two reserved bytes followed by an array
# of six key codes. An empty slot contains zero (no event).
REPORT = bytes([0x05, 1, 0x09, 6, 0xA1, 1,
                0x75, 8, 0x95, 2, 0x81, 1,
                0x05, 7, 0x19, 0, 0x29, 8, 0x15, 0, 0x25, 8,
                0x95, 6, 0x81, 0, 0xC0])
HID = bytes([9, 0x21, 0x11, 1, 0, 1, 0x22, len(REPORT), 0])
CONFIG = (bytes([9, 2, 34, 0, 1, 1, 0, 0x80, 50,
                 9, 4, 0, 0, 1, 3, 0, 0, 0])             # HID interface zero
          + HID + bytes([7, 5, 0x81, 3, 8, 0, 10]))       # IN 1, 8 bytes, 10 ms


def report(switches):
    """Pack the active keys in letter order with trailing zeroes."""
    keys = [4 + i for i in range(5) if switches & (1 << i)]
    return bytes([0, 0] + keys + [0] * (6 - len(keys)))


def descriptors(vid, pid):
    name = b"K\0e\0y\0s\0"
    return {
        (1, 0): bytes([18, 1, 0x10, 1, 0, 0, 0, 8]) + struct.pack("<HH", vid, pid)
                + bytes([0, 1, 0, 1, 0, 1]),
        (2, 0): CONFIG,
        (3, 0): bytes([4, 3, 9, 4]),
        (3, 1): bytes([2 + len(name), 3]) + name,
        (0x21, 0, 0): HID,
        (0x22, 0, 0): REPORT,
    }


class Keyboard:
    def __init__(self, dev, vid, pid):
        if dev.interrupt is None or dev.interrupt.endpoint != 1:
            raise ValueError("use a full-speed device with interrupt_in=1")
        self._ep = dev.interrupt
        self.control = Control(dev, descriptors(vid, pid), vendor=self._request)
        self._levels = self._idle = self._when = 0
        self._changes = []
        self.dropped = 0
        self._last = self._pending = None

    def _request(self, kind, request, value, index, length):
        if index != 0:
            return None
        if (kind, request, value) == (0xA1, 1, 0x100):   # GET_REPORT, input
            return report(self._levels)
        if (kind, request, value) == (0xA1, 2, 0):       # GET_IDLE
            return bytes([self._idle])
        if (kind, request, value & 255, length) == (0x21, 10, 0, 0):
            self._idle = value >> 8                     # SET_IDLE, 4 ms units
            return b""
        return None

    def poll(self, switches, now_ms):
        """Sample five switches, service both endpoints and return any control
        event. Pass a monotonically increasing time in milliseconds.
        """
        self._levels = switches & 31
        event = self.control.poll()
        if event:
            if event[0] == "RESET" or (event[0] == "SETUP" and event[1][:2] in (b"\0\x05", b"\0\x09")):
                # Bus reset, SET_ADDRESS or SET_CONFIGURATION. In particular,
                # selecting the same configuration again restarts at DATA0.
                self._ep.reset()
                self._idle = 0
                self._last = self._pending = None
                self._changes.clear()
        if self.control.configuration == 1:
            previous = self._pending if self._pending is not None else self._last
            if self._changes:
                previous = self._changes[-1]
            if self._levels != previous:
                if len(self._changes) == MAX_CHANGES:
                    # Preserve the oldest changes and converge to the real
                    # switches. A lost release could leave a key held down.
                    self._changes.pop()
                    self.dropped += 1
                if not self._changes or self._levels != self._changes[-1]:
                    self._changes.append(self._levels)
            if not self._ep.sent():
                return event
            if self._pending is not None:
                self._last, self._pending = self._pending, None
                self._when = now_ms
            if self._changes or (self._idle and now_ms - self._when >= 4 * self._idle):
                level = self._changes.pop(0) if self._changes else self._levels
                self._ep.queue(report(level))
                self._pending = level
        return event
