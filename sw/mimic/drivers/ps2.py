"""PS/2, the keyboard and mouse connector: host drivers for
sw/examples/ps2_tx.pio (the keyboard's side) and ps2_rx.pio (the
computer's side).

    kb = Ps2Keyboard(host, sm, ps2_tx, data, clock, clk_hz)
    kb.press(0x1C)                  # scan code of the A key: make, then break (F0 1C)

    pc = Ps2Host(host, sm, ps2_rx, data, clk_hz)
    for byte in pc.read():          # None for a frame whose parity or stop bit is wrong
        ...

Both lines are open drain: wire each to a pull-up. The clock is the pad
after the data pad in `Ps2Host`; in `Ps2Keyboard` it is named.
"""
from ..host import SMConfig, _check


def frame(byte):
    """Start bit, eight bits least significant first, odd parity, stop bit."""
    _check(byte, 255, "PS/2 byte")
    bits = [(byte >> k) & 1 for k in range(8)]
    return [0] + bits + [1 - (sum(bits) & 1)] + [1]


class Ps2Keyboard:
    def __init__(self, host, sm, prog, data, clock, clk_hz, clock_hz=12800):
        """The keyboard makes the clock: six ticks a bit, 10 to 16.7 kHz
        allowed, 12.8 kHz unless told otherwise."""
        self.host, self.sm = host, sm
        both = (1 << data) | (1 << clock)
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(data, 1).set_sideset_pins(clock).set_out_shift(True, False, 32)
        c.set_clkdiv(clk_hz / (6 * clock_hz))
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, both)                     # a 0 in both latches: a pad that drives pulls its line low
        host.sm_set_pindirs(sm, 0, both)                  # ... and for now neither drives
        host.set_enabled(1 << sm)

    def send(self, byte):
        """One byte. The program writes pad directions, so the frame is
        queued inverted: a 1 means "pull low"."""
        self.host.put_blocking(self.sm, sum((1 - bit) << k for k, bit in enumerate(frame(byte))))

    def press(self, scancode):
        """A key pressed and let go (scan code set 2: the code, then F0 and
        the code again)."""
        for byte in (scancode, 0xF0, scancode):
            self.send(byte)


class Ps2Host:
    def __init__(self, host, sm, prog, data, clk_hz, watchdog_log2=7, tick_hz=None):
        """watchdog_log2: a frame that stops in the middle is dropped after
        2^this ticks without a clock edge (None: never, and the frames after
        it would all be read out of step). tick_hz: the machine's tick; the
        chip's clock unless given. 128 ticks should be a few bit times."""
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(data).set_in_shift(True, True, 10)
        if tick_hz is not None:
            c.set_clkdiv(clk_hz / tick_hz)
        if watchdog_log2 is not None:
            c.set_watchdog(prog.public["resync"], watchdog_log2)
        host.sm_init(sm, c, initial_pc=1)                 # (address 0 is where the watchdog sends it)
        host.set_enabled(1 << sm)

    def read(self):
        """The bytes since the last call; None for a frame whose parity or
        stop bit is wrong."""
        out = []
        while not self.host.rx_empty(self.sm):
            w = self.host.get(self.sm) >> 22
            byte, parity, stop = w & 0xFF, (w >> 8) & 1, (w >> 9) & 1
            out.append(byte if stop and (bin(byte).count("1") + parity) & 1 else None)
        return out
