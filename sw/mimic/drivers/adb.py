"""Chosen ADB Talk register 0, address 2, two-byte replies."""
from ..host import SMConfig


class Adb:
    def __init__(self, host, sm, prog, pin, clk_hz=40e6):
        if not 0 <= pin < 8:
            raise ValueError("use a pulled-up bidirectional pad")
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_clkdiv(clk_hz / 1e6)
        c.set_set_pins(pin, 1).set_in_pins(pin)
        c.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
        host.sm_init(sm, c)
        host.sm_set_pindirs(sm, 0, 1 << pin)
        host.sm_set_pins(sm, 0, 1 << pin)
        host.set_enabled(1 << sm)

    def talk(self):
        """With adb_controller, ask for a register."""
        self.host.put_blocking(self.sm, 0x2c << 24)
        return self.host.get_blocking(self.sm)

    def prepare(self, value):
        """With adb_device, queue one reply before the next command."""
        if not 0 <= value <= 65535:
            raise ValueError("expected two bytes")
        self.host.put_blocking(self.sm, (0x2c << 24) | (1 << 23) | (value << 7))
