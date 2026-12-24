# SPDX-License-Identifier: Apache-2.0
"""MicroPython. Install a trusted local image immediately after hardware reset.

This overwrites the whole SRAM. Supply an idle full-speed pair on GPIO2/3
and a low request input on GPIO0. Do not access the port after running.
"""
from hashlib import sha256
import time

from mimic import regs as R

MAGIC = b"MRPT\x01"
MODES = ("single", "request", "sof", "recover")
IDLE = 127
MAX_RECORDS = 2048
LIMIT = 8 + 5 * MAX_RECORDS + 32
# Check the two optional controls when the staged register map has them.
STOPPED = (R.CTRL, R.DBG_PADOE, R.IRQ, R.SYSCFG, R.PAGE_LOAD, R.STREAM_TX, R.STREAM_RX,
           R.INPUT_SYNC_BYPASS, R.PAD_IN_INV, R.PAD_OUT_INV, R.PAD_OE_INV)
if hasattr(R, "PIO_COMPAT"):
    STOPPED += (R.PIO_COMPAT,)
if hasattr(R, "PAGE_ORDER"):
    STOPPED += (R.PAGE_ORDER,)


def preflight(bus):
    if bus.read(R.ID) != R.ID_VALUE:
        raise ValueError("unexpected chip ID")
    for reg in STOPPED:
        if bus.read(reg):
            raise ValueError("start with a freshly reset, stopped chip")
    if bus.read(R.PINS) & 13 != 8:
        raise ValueError("expected GPIO0 low and D+/D- idle J")


def check(image):
    if len(image) < 45 or len(image) > LIMIT or image[:5] != MAGIC:
        raise ValueError("bad report image")
    count = int.from_bytes(image[6:8], "little")
    if len(image) != 8 + 5 * count + 32 or image[5] >= len(MODES):
        raise ValueError("bad image length or mode")
    if sha256(image[:-32]).digest() != image[-32:]:
        raise ValueError("image checksum mismatch")
    return MODES[image[5]]


def install_after_reset(bus, image):
    mode = check(image)
    preflight(bus)
    for i in range(8, len(image) - 32, 5):
        command = image[i]
        value = int.from_bytes(image[i+1:i+5], "little")
        if command == IDLE:
            bus.idle(value)
            if hasattr(time, "sleep_us"):
                time.sleep_us((value + 47) // 48)
        elif command & 128:
            bus.write(command & 127, value)
        elif bus.read(command) != value:
            bus.write(R.CTRL, 0)
            raise ValueError("readback failed at register %02x" % command)
    return mode


def load_after_reset(bus, path="report.bin"):
    with open(path, "rb") as image:
        return install_after_reset(bus, image.read(LIMIT + 1))
