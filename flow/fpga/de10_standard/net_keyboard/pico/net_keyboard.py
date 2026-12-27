# SPDX-License-Identifier: Apache-2.0
"""A USB keyboard that is typed on over Ethernet, and then no host.

    >>> import net_keyboard
    >>> net_keyboard.run()

Three steps, with pc/type_over_ethernet.py running on the laptop:

    1  receive one UDP packet from the laptop and keep its header
    2  introduce the chip to the computer as a USB keyboard
    3  change the chip's programs between two of the computer's questions

From then on the eight bytes at the end of each of the laptop's packets are
the keyboard's report. After step 3 the Pico may be unplugged. README.md has
the wiring."""
import gc
import time

import resident
import resident_image as image
from mimic import regs as R
from mimic.drivers.usb_device import Control, UsbDevice
from mimic.host import SMConfig

VENDOR, PRODUCT = 0x1209, 0x0003    # pid.codes' numbers for tests. 0001 and 0002 are other demonstrations
INTERVAL = 32                       # ms between the computer's questions. Step 3 must fit in one gap
QUIET = 2000                        # ms without a request before the keyboard counts as accepted
NOTHING = bytes(8)                  # the report of a keyboard with no key down

# A keyboard as the HID specification's appendix B has it, without lights:
# a byte of modifiers, one constant byte, six keys.
REPORT = bytes([0x05, 1, 0x09, 6, 0xA1, 1,
                0x05, 7, 0x19, 0xE0, 0x29, 0xE7, 0x15, 0, 0x25, 1, 0x75, 1, 0x95, 8, 0x81, 2,
                0x95, 1, 0x75, 8, 0x81, 1,
                0x19, 0, 0x29, 0x65, 0x15, 0, 0x25, 0x65, 0x95, 6, 0x75, 8, 0x81, 0, 0xC0])
HID = bytes([9, 0x21, 0x11, 1, 0, 1, 0x22, len(REPORT), 0])
DEVICE = bytes([18, 1, 0x10, 1, 0, 0, 0, 8,
                VENDOR & 255, VENDOR >> 8, PRODUCT & 255, PRODUCT >> 8, 0, 1, 0, 1, 0, 1])
CONFIGURATION = (bytes([9, 2, 34, 0, 1, 1, 0, 0x80, 50,     # one configuration, bus powered, 100 mA
                        9, 4, 0, 0, 1, 3, 0, 0, 0])         # one interface: a HID device
                 + HID + bytes([7, 5, 0x81, 3, 8, 0, INTERVAL]))    # endpoint 1: eight bytes
NAME = b"\x0c\x03M\0i\0m\0i\0c\0"
DESCRIPTORS = {(1, 0): DEVICE, (2, 0): CONFIGURATION, (3, 0): bytes([4, 3, 9, 4]), (3, 1): NAME,
               (0x21, 0, 0): HID, (0x22, 0, 0): REPORT}
USB = {"usb_token": image.usb_token, "usb_data": image.usb_data, "usb_in": image.usb_in, "usb_hs": image.usb_hs}

try:
    from time import ticks_ms, ticks_diff
except ImportError:                 # Python on a computer
    def ticks_ms():
        return int(time.monotonic() * 1000)

    def ticks_diff(a, b):
        return a - b


class Capture:
    """Machine 0 writes one Ethernet frame into the store. Nothing is sent."""
    ROOM = 1518 * 8
    WORDS = ROOM // 16 + 2

    def __init__(self, host):
        self.host, self.p = host, image.capture
        p = self.p
        host.manchester_rx_clock(48, follow=True)
        host.load_program(p, 0)
        cfg = SMConfig.for_program(p)
        cfg.set_jmp_pin(R.VPIN_LINE).set_set_pins(R.VPIN_CRC_LSB, 1).set_in_pins(R.VPIN_CRC_OK)
        cfg.set_in_shift(True, True, 16).set_out_shift(False, False, 32).set_fifo_join("rx")
        cfg.set_host_width(16, rx_top=True).set_status_irq(5).set_coder().set_crc().set_watchdog(p.public["end"], 3)
        host.sm_init(0, cfg)
        host.crc_config(0, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True)
        host.coder_config(nrzi=False, stuff=0, pair=6, manchester=True)
        host.set_enabled(1)

    def listen(self):
        self.host.bus.write(R.STREAM_RX, 1 << 31 | self.WORDS << 16)
        self.host.bus.write(R.IRQ_FORCE, 1 << 5)

    def poll(self):
        """None until a frame has ended, then (frame without its checksum, good)."""
        bus = self.host.bus
        bus.idle(1)
        if bus.read(R.IRQ) >> 5 & 1 or bus.read(R.sm_reg(0, R.SM_ADDR)) >= self.p.public["idle"]:
            return None
        left = bus.read(R.sm_reg(0, R.SM_DBG_X))
        bits = self.ROOM - left if left <= self.ROOM else self.ROOM + 1
        full = bits // 16
        if bus.read(R.STREAM_RX) & 0x3FF < full + 2:
            return None
        good = bus.read(R.sm_reg(0, R.SM_DBG_OSR)) & 1
        bus.write(R.STREAM_RX, 0)
        bus.write(R.STORE_PTR, 0)
        out = bytearray()
        for _ in range(min(full, 40)):          # our own packets have 32 words. More tells nothing
            w = bus.read(R.STORE_DATA)
            out.append(w & 0xFF)
            out.append(w >> 8 & 0xFF)
        return bytes(out[:-4]) if bits == 512 else bytes(out), bool(good and bits % 8 == 0 and bits >= 512)


def learn(host, log, running):
    """Step 1. Returns the header of the laptop's packets."""
    host.clear()
    net = Capture(host)
    net.listen()
    others = bad = 0
    while running():
        got = net.poll()
        if got is None:
            continue
        frame, good = got
        net.listen()
        flow = resident.learn(frame) if good else None
        if flow is not None:
            host.bus.write(R.STREAM_RX, 0)
            log("learned from %s to %s, after %d other and %d damaged frames"
                % (".".join(str(b) for b in flow[26:30]), ".".join(str(b) for b in flow[30:34]), others, bad))
            return flow
        if good:
            others += 1
        else:
            bad += 1
        if (others + bad) % 20 == 0:
            log("still waiting: %d other and %d damaged frames" % (others, bad))
    return None


def hid(kind, request, value, index, length):
    """The questions that only a HID device gets."""
    if index:
        return None
    if (kind, request, value) == (0xA1, 1, 0x100):          # GET_REPORT
        return NOTHING
    if (kind, request, value) == (0xA1, 2, 0):              # GET_IDLE
        return b"\0"
    if (kind, request, value & 255, length) == (0x21, 10, 0, 0):    # SET_IDLE
        return b""
    return None


def introduce(host, log, running, flow, clock=ticks_ms):
    """Step 2. Returns the USB address and the prepared switch right after
    the computer has collected a report, so that its next question is a whole
    interval away."""
    host.clear()
    dev = UsbDevice(host, USB, dp=3, clk_hz=48000000, full_speed=True, interrupt_in=1)
    ep0, ep1 = Control(dev, DESCRIPTORS, vendor=hid), dev.interrupt
    resident.early(host, flow)
    log("plug in the USB plug now")
    reset, tape, sent, since = False, None, 0, clock()
    while running():
        event = ep0.poll()
        if event:
            since, sent = clock(), 0
            if event[0] == "RESET" or event[0] == "SETUP" and event[1][:2] in (b"\0\x05", b"\0\x09"):
                ep1.reset()                                 # the computer starts again at DATA0
                tape = None
            if event[0] == "RESET":
                if not reset:
                    log("bus reset")
                reset = True
                continue
            if event[0] == "SETUP":
                log("request %s address %d" % (" ".join("%02x" % b for b in event[1]), dev.addr))
        reset = False
        if ep0.configuration != 1 or ep0._tx or not dev.sent():
            continue
        if tape is None:
            if ticks_diff(clock(), since) >= QUIET:
                tape = resident.switch(host, flow, dev.addr)
                sent = 0
            continue
        # An even number of empty reports leaves the computer waiting for
        # DATA0, which is what the resident programs send first.
        if ep1.sent():
            if sent and ep1._next == "DATA0":
                return dev.addr, tape
            if ep1._next == "DATA1":
                # The last one. With the memory cleared now, no clearing
                # falls into the switch.
                gc.collect()
            ep1.queue(NOTHING)
            sent += 1
    return None


def run(host=None, log=print, running=None, clock=ticks_ms, xfer=None):
    if running is None:
        def running():
            return True
    board = host is None
    if board:
        import pico_fpga
        host = pico_fpga.connect(clk_hz=48000000)
        if host.bus.read(R.ID) != R.ID_VALUE:
            raise RuntimeError("the chip does not answer: SW8 down, and look at the four SPI wires")
    log("1 of 3: waiting for a packet from the laptop")
    flow = learn(host, log, running)
    if flow is None:
        return None
    log("2 of 3: USB")
    got = introduce(host, log, running, flow, clock)
    if got is None:
        return None
    address, tape = got
    start = clock()
    resident.play(tape, xfer or host.bus.xfer)
    took = ticks_diff(clock(), start)
    log("3 of 3: the chip is on its own, as USB device %d (changed over in %d ms, %d allowed)"
        % (address, took, INTERVAL - 4))
    if took > INTERVAL - 4:
        log("that was too slow: the computer may have asked in between. Watch whether the keyboard stays")
    if board:
        from machine import Pin
        for n in (16, 18, 19):
            Pin(n, Pin.IN)
        Pin(17, Pin.IN, Pin.PULL_UP)
        log("put SW8 up, then unplug the Pico")
    return flow, address
