"""Simulation only. Feed the Pico scripts to Verilated pins."""
import ctypes
import os
import shutil
import tempfile
import sys
from pathlib import Path

from mimic.host import Host
from mimic.spi import SpiBus
import selftest
import store_demo


class Chip:
    def __init__(self, lib, pulls=255):
        self.tick = ctypes.CDLL(str(lib)).clocks
        self.trace = bytearray()
        self.pulls = pulls
        self.tick(20, -1, pulls, None)
        self.advance(20)
        self.host = Host(SpiBus(self.xfer, self.advance))

    def advance(self, n, spi=1):
        buf = ctypes.create_string_buffer(n)
        state = self.tick(n, spi, self.pulls, buf)
        self.trace.extend(buf.raw)
        return state

    def xfer(self, tx):
        rx = bytearray()
        self.advance(12, 0)
        for byte in tx:
            got = 0
            for i in reversed(range(8)):
                line = ((byte >> i) & 1) << 2
                got = got * 2 + ((self.advance(12, line) >> 19) & 1)
                self.advance(12, line | 2)
            rx.append(got)
        self.advance(12, 0)
        self.advance(24)
        return rx


def gates(lib):
    chip = Chip(lib)
    sw = Path(__file__).resolve().parents[4] / 'sw'
    old = Path.cwd()
    with tempfile.TemporaryDirectory() as root:
        # Match the Pico filesystem for witness.files.
        for name in store_demo.FILES:
            dest = Path(root) / name
            dest.parent.mkdir(exist_ok=True)
            shutil.copy(sw / ('' if '/' in name else 'board') / name, dest)
        try:
            os.chdir(root)
            for script in (selftest, store_demo):
                if script.run(chip.host) is not True:
                    sys.exit('STOP ' + script.__name__)
        finally:
            os.chdir(old)


def usb(lib):
    import usb_demo
    from mimic import peers_usb as peer
    chip = Chip(lib, 8)
    usb_demo.run(chip.host, seconds=0)
    chip.trace.clear()
    line = peer.Line(16.04).idle(50)
    line.send(peer.token('SETUP', 0, 0)).idle(3)
    line.send(peer.data('DATA0', peer.get_descriptor(1, 0, 64))).idle(80)
    for plus, minus in line.wave:
        chip.pulls = plus * 4 + minus * 8
        chip.advance(1)
    return bytes((x >> 2) & 3 for x in chip.trace)


def uart(lib):
    chip = Chip(lib, 255)
    if not selftest.run(chip.host):
        sys.exit('STOP UART')
    chip.advance(400)
    return bytes((x >> 4) & 1 for x in chip.trace)
