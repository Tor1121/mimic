"""Chosen Joybus controller state poll. One preloaded reply per command."""
from ..host import SMConfig


class Joybus:
    def __init__(self, host, sm, prog, pin, device, clk_hz=40e6):
        if not 0 <= pin < 8:
            raise ValueError("use a pulled-up bidirectional pad")
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_clkdiv(clk_hz / 4e6)
        c.set_set_pins(pin, 1).set_in_pins(pin)
        c.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
        if device:
            c.set_wrap(prog.public['device'], prog.public['release_line'])
        else:
            c.set_wrap(prog.public['poll'], prog.wrap)
        host.sm_init(sm, c, initial_pc=prog.public['device' if device else 'poll'])
        host.sm_set_pindirs(sm, 0, 1 << pin)
        host.sm_set_pins(sm, 0, 1 << pin)
        host.set_enabled(1 << sm)

    def poll(self):
        self.host.put_blocking(self.sm, 1 << 24)
        return self.host.get_blocking(self.sm)

    def prepare(self, state):
        if not 0 <= state < 1 << 32:
            raise ValueError("expected four bytes")
        self.host.put_blocking(self.sm, state)
