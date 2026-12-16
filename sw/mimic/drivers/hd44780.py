"""Chosen HD44780U four-bit interface, 5 V timing with suitable level shifting."""
from ..host import SMConfig


class Lcd:
    def __init__(self, host, sm, prog, pin=0, clk_hz=40e6):
        if not 0 <= pin <= 4:
            raise ValueError("DB4..7 need four bidirectional pads")
        self.host, self.sm = host, sm
        self.delay = 12
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(pin, 6).set_set_pins(pin, 4).set_sideset_pins(pin + 6)
        c.set_in_pins(pin).set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        c.set_clkdiv(clk_hz / 250000)
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, 127 << pin)
        host.sm_set_pindirs(sm, 112 << pin, 127 << pin)
        host.set_enabled(1 << sm)

    def nibble(self, pins, delay=0, read=False):
        self.host.put_blocking(self.sm, (pins << 17) | (int(read) << 16) | delay)

    def initialize(self):
        for n, ticks in [(3, 4000), (3, 1100), (3, 30), (2, 12)]:
            self.nibble(n, ticks)
        for cmd in (0x28, 0x08, 0x01, 0x06, 0x0c):
            self.write(cmd, data=False)

    def write(self, byte, data=True):
        if not 0 <= byte <= 255:
            raise ValueError("expected one byte")
        rs = 16 if data else 0
        self.nibble(rs | (byte >> 4), self.delay)
        self.nibble(rs | (byte & 15))
        self.delay = 500 if not data and byte <= 3 else 12

    def status(self):
        self.nibble(32, read=True)
        self.nibble(32, read=True)
        return (self.host.get_blocking(self.sm) << 4) | self.host.get_blocking(self.sm)


def prepare_status(host, sm, prog, value, pin=0, clk_hz=40e6):
    """Respond as a display on a status-only bus, one preloaded byte."""
    if not 0 <= pin <= 4 or not 0 <= value <= 255:
        raise ValueError("expected four bidirectional pads and one byte")
    host.load_program(prog, sm)
    c = SMConfig.for_program(prog)
    c.set_in_pins(pin).set_out_pins(pin, 4).set_set_pins(pin, 4)
    c.set_out_shift(True, False, 32).set_clkdiv(clk_hz / 40e6)
    host.sm_init(sm, c)
    host.sm_set_pindirs(sm, 0, 15 << pin)
    host.put(sm, (value >> 4) | ((value & 15) << 4))
    host.set_enabled(1 << sm)
