"""RC5 infrared remote control: host drivers for sw/examples/rc5.pio.

    tx = Rc5Tx(host, sm, progs["rc5_tx"], led_pin, clk_hz)
    tx.send(address=5, command=0x35)            # a new press: the toggle bit flips
    tx.send(address=5, command=0x35, held=True) # the key still held: same toggle bit

    rx = Rc5Rx(host, sm, progs["rc5_rx"], pin, clk_hz)   # behind an IR receiver module
    for got in rx.poll():
        if got is not None:
            toggle, address, command = got
"""
from ..host import SMConfig, _check

CARRIER_HZ = 36000
BAD = 0xFFFFFFFF


class Rc5Tx:
    def __init__(self, host, sm, prog, pin, clk_hz):
        self.host, self.sm, self.toggle = host, sm, 0
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_set_pins(pin, 1).set_out_shift(False, False, 32)
        c.set_clkdiv(clk_hz / (4 * CARRIER_HZ))           # a tick is a quarter of a carrier period
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, 1 << pin)                 # the LED off
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def send(self, address, command, held=False):
        _check(address, 31, "RC5 address")
        _check(command, 63, "RC5 command")
        if not held:
            self.toggle ^= 1
        frame = (0b11 << 12) | (self.toggle << 11) | ((address & 0x1F) << 6) | (command & 0x3F)
        self.host.put_blocking(self.sm, frame << 18)


class Rc5Rx:
    def __init__(self, host, sm, prog, pin, clk_hz):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(False, True, 13)
        c.set_watchdog(prog.public["abort"], 5)
        c.set_clkdiv(clk_hz / (CARRIER_HZ / 64 * 16))     # a bit is 64 carrier periods, and sixteen ticks
        host.sm_init(sm, c, initial_pc=prog.public["start"])
        host.set_enabled(1 << sm)

    def poll(self):
        """What has arrived since the last call: (toggle, address, command)
        for a command; None for something that was not one, or whose
        second start bit is missing."""
        out = []
        while not self.host.rx_empty(self.sm):
            word = self.host.get(self.sm)
            bits = ~word & 0x1FFF                          # the levels are the bits inverted
            if word == BAD or not bits >> 12:
                out.append(None)
            else:
                out.append(((bits >> 11) & 1, (bits >> 6) & 0x1F, bits & 0x3F))
        return out
