"""Unix MicroPython stand-in for the Pico's machine module. SPI goes to RTL."""
import binascii
import sys


class Pin:
    OUT = 1
    cs = 1

    def __init__(self, n, mode=None, value=None):
        self.n = n
        if n == 17:
            assert mode == self.OUT and value == 1

    def value(self, level):
        assert self.n == 17 and level != Pin.cs
        Pin.cs = level


class SPI:
    def __init__(self, number, baudrate, polarity, phase, sck, mosi, miso):
        assert (number, baudrate, polarity, phase) == (0, 1000000, 0, 0)
        assert (sck.n, mosi.n, miso.n) == (18, 19, 16)

    def write_readinto(self, tx, rx):
        assert Pin.cs == 0
        print("SPI", binascii.hexlify(tx).decode())
        sys.stdout.flush()
        line = sys.stdin.readline().strip()
        if line == "stop":
            Pin.cs = 1
            raise KeyboardInterrupt
        assert len(line) == len(tx) * 2
        rx[:] = binascii.unhexlify(line)


sys.modules["machine"] = sys.modules[__name__]
