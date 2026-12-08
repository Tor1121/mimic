"""DALI (building lighting): host drivers for sw/examples/dali.pio (the
controller's side, sending a command) and sw/examples/dali_rx.pio (the
lamp's side, receiving one).

    rx = DaliRx(host, sm, prog, pin, div)
    for got in rx.poll():
        if got is not None:
            address, data = got

`div` is clocks per tick; a bit is sixteen ticks, so for DALI's 1,200 bits a
second the tick is 52 microseconds.
"""
from ..host import SMConfig


class DaliTx:
    def __init__(self, host, sm, prog, pin, div):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_set_pins(pin, 1).set_out_shift(False, False, 32).set_clkdiv(div)
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 1 << pin, 1 << pin)          # the line rests high
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def send(self, address, data):
        """A command: the start bit, then the two bytes."""
        self.host.put_blocking(self.sm, (1 << 31) | (address & 0xFF) << 23 | (data & 0xFF) << 15)


BAD = 0xFFFFFFFF            # what dali_rx sends for something that was not a command


class DaliRx:
    def __init__(self, host, sm, prog, pin, div):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(False, True, 16)
        c.set_watchdog(prog.public["abort"], 5).set_clkdiv(div)
        host.sm_init(sm, c, initial_pc=prog.public["start"])
        host.set_enabled(1 << sm)

    def poll(self):
        """What has arrived since the last call: (address, data) for a
        command, None for something that began like one and was not."""
        out = []
        while not self.host.rx_empty(self.sm):
            word = self.host.get(self.sm)
            out.append(None if word == BAD else ((word >> 8) & 0xFF, word & 0xFF))
        return out
