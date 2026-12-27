"""Simulation only. Feed the Pico scripts to Verilated pins."""
import ctypes
import sys

from types import SimpleNamespace
import selftest
import store_demo


class Chip:
    def __init__(self, lib, pulls=255):
        self.tick = ctypes.CDLL(str(lib)).clocks
        self.trace = bytearray()
        self.pulls = pulls
        self.tick(20, -1, pulls, None)
        self.advance(20)
        def exchange(tx, rx):
            rx[:] = self.xfer(tx)

        class Pin:
            OUT = 1

            def __init__(self, number, *args, **kwargs):
                self.number = number

            def value(self, level):
                assert self.number == 17

        def spi(index, **opts):
            assert index == opts['polarity'] == opts['phase'] == 0
            assert [opts[k].number for k in ('sck', 'mosi', 'miso')] == [18, 19, 16]
            return SimpleNamespace(write_readinto=exchange)

        sys.modules['machine'] = SimpleNamespace(Pin=Pin, SPI=spi)
        import pico_fpga
        pico_fpga.SPI = spi
        self.host = pico_fpga.connect()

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
    from mimic import regs as R
    for _ in range(3):
        if chip.host.bus.read(R.ID) != R.ID_VALUE:
            sys.exit('STOP identity')
    for script in (selftest, store_demo):
        if script.run(chip.host) is not True:
            sys.exit('STOP ' + script.__name__)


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
    return bytes(chip.trace)
