"""Baseband EM4100 Manchester transmitter for sw/examples/em4100.pio.

    tag = Em4100(host, sm, progs["em4100"], pin, clk_hz)
    tag.start(0x1203456789)     # version/customer byte, then 32 data bits
"""
from ..host import SMConfig


def frame(tag):
    """Nine ones, ten nibbles with even row parity, column parity, stop."""
    if not 0 <= tag < 1 << 40:
        raise ValueError("expected a 40-bit tag")
    word, columns = 0x1FF, 0
    for shift in range(36, -1, -4):
        row = (tag >> shift) & 15
        columns ^= row
        parity = (row ^ (row >> 1) ^ (row >> 2) ^ (row >> 3)) & 1
        word = (word << 5) | (row << 1) | parity
    return (word << 5) | (columns << 1)


class Em4100:
    """Generate switch control at the nominal field rate, without an RF front end."""

    def __init__(self, host, sm, prog, pin, clk_hz, field_hz=125000, cycles=64):
        if not 0 <= pin < 16 or not 100000 <= field_hz <= 150000 or cycles not in (32, 64):
            raise ValueError("use pad 0..15, 100..150 kHz and 32 or 64 field cycles")
        self.host, self.sm, self.pin = host, sm, pin
        self.config = SMConfig.for_program(prog)
        self.config.set_set_pins(pin, 1).set_out_shift(False, False, 32)
        self.config.set_clkdiv(clk_hz * cycles / (32 * field_hz))
        host.load_program(prog, sm)

    def start(self, tag):
        """Repeat a tag continuously until stopped or restarted."""
        word = frame(tag)
        host, sm = self.host, self.sm
        host.sm_init(sm, self.config)
        host.sm_set_pins(sm, 1 << self.pin, 1 << self.pin)
        host.sm_set_pindirs(sm, 1 << self.pin, 1 << self.pin)
        host.put(sm, word >> 32)
        host.put(sm, word & 0xFFFFFFFF)
        host.set_enabled(1 << sm)

    def stop(self):
        """Leave the modulator off."""
        self.host.set_enabled(1 << self.sm, False)
        self.host.sm_set_pins(self.sm, 1 << self.pin, 1 << self.pin)
