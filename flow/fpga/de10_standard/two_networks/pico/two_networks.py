# SPDX-License-Identifier: Apache-2.0
"""One chip between an Ethernet cable and a USB plug, and then no host.

    >>> import two_networks
    >>> two_networks.run()

Three steps, with the program pc/two_networks.py running on the laptop:

    1  receive one UDP packet from the laptop and keep its header
    2  be a USB device until the laptop says "go"
    3  load resident.py into the chip and let go of it

After step 3 the Pico may be unplugged. README.md has the wiring."""
import time

import resident
import resident_image as image
from mimic import regs as R
from mimic.drivers.usb_device import Control, UsbDevice
from mimic.drivers.usb_panel import WinUsb, requests, utf16
from mimic.host import SMConfig

VENDOR, PRODUCT = 0x1209, 0x0002    # pid.codes' numbers for tests. 0001 was the switch panel and the keyboard
GUID = "{8d2c5f0e-6c0b-4a55-9b6e-3d0c1a7f2b61}"
GO = 3                              # the laptop's request that ends step 2


def string(text):
    data = utf16(text)
    return bytes([2 + len(data), 3]) + data


DEVICE = bytes([18, 1, 0x00, 0x02, 0xFF, 0, 0, 8,
                VENDOR & 255, VENDOR >> 8, PRODUCT & 255, PRODUCT >> 8,
                0x00, 0x01, 1, 2, 0, 1])
CONFIGURATION = bytes([9, 2, 25, 0, 1, 1, 0, 0x80, 50,      # one configuration, bus powered, 100 mA
                       9, 4, 0, 0, 1, 0xFF, 0, 0, 0,        # one vendor interface
                       7, 5, 0x81, 3, 8, 0, 1])             # endpoint 1: eight bytes, asked for every ms
DESCRIPTORS = {(1, 0): DEVICE, (2, 0): CONFIGURATION, (3, 0): bytes([4, 3, 9, 4]),
               (3, 1): string("Mimic"), (3, 2): string("two networks")}
USB = {"usb_token": image.usb_token, "usb_data": image.usb_data, "usb_in": image.usb_in, "usb_hs": image.usb_hs}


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
        """None until a frame has ended, then (frame without CRC, good)."""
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


def introduce(host, log, running):
    """Step 2. Returns the USB address once the laptop has said go."""
    host.clear()
    winusb = WinUsb(GUID)
    heard = []

    def go(kind, request, value, index, length):
        if (kind, request, length) != (0x40, GO, 0):
            return None
        heard.append(1)
        return b""

    descriptors = dict(DESCRIPTORS)
    descriptors.update(winusb.descriptors)
    dev = UsbDevice(host, USB, dp=3, clk_hz=48000000, full_speed=True, interrupt_in=1)
    ep0 = Control(dev, descriptors, vendor=requests(winusb, go))
    log("plug in the USB plug now")
    reset = False
    while running():
        event = ep0.poll()
        if event and event[0] == "RESET":
            if not reset:
                log("bus reset")
            del heard[:]
            reset = True
            continue
        reset = False
        if event and event[0] == "SETUP":
            log("request %s address %d" % (" ".join("%02x" % b for b in event[1]), dev.addr))
        if heard and ep0.configuration == 1 and not ep0._tx and dev.sent():
            return dev.addr
    return None


def take_over(host, flow, address):
    """Step 3. Nothing touches the chip after this."""
    host.bus.write(R.STREAM_RX, 0)
    host.clear()
    resident.install(host, flow, address)


def run(host=None, log=print, running=None):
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
    address = introduce(host, log, running)
    if address is None:
        return None
    start = time.time()
    take_over(host, flow, address)
    log("3 of 3: the chip is on its own, as USB device %d (loaded in %.1f s)" % (address, time.time() - start))
    if board:
        from machine import Pin
        for n in (16, 18, 19):
            Pin(n, Pin.IN)
        Pin(17, Pin.IN, Pin.PULL_UP)
        log("put SW8 up, then unplug the Pico")
    return flow, address
