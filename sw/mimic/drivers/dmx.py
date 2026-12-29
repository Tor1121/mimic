"""DMX512: host drivers for sw/examples/dmx_tx.pio (a transmitter) and
sw/examples/dmx_rx.pio (a receiver, and a bridge from DMX512 to an LED strip
that needs no host once it is set up)."""
from .. import isa
from .. import regs as R
from ..host import SMConfig, _check


class DmxTx:
    def __init__(self, host, sm, prog, pin, clk_hz=40e6):
        self.host, self.sm = host, sm
        self.frame, self.slot = prog.public["frame"], prog.public["slot"]
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(pin, 1).set_sideset_pins(pin)
        c.set_out_shift(True, False, 32)
        c.set_fifo_join("tx")                 # eight slots of slack for a slow host
        c.set_host_width(8)                   # one byte on SPI per slot
        c.set_clkdiv(clk_hz / 1e6)            # one cycle per microsecond
        host.sm_init(sm, c, initial_pc=self.slot)
        host.sm_set_pins(sm, 1 << pin, 1 << pin)      # idle level before driving
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def idle(self):
        """True when every slot handed over has left the pin."""
        return (self.host.tx_empty(self.sm)
                and self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) == self.slot)

    def send(self, slots, start_code=0, timeout=1_000_000):
        """Send one frame: break, mark, the start code and `slots` (up to 512
        bytes). Returns when the last byte is in the FIFO."""
        if len(slots) > 512:
            raise ValueError("a DMX512 frame has at most 512 slots")
        _check(start_code, 255, "DMX start code")
        slots = list(slots)
        for byte in slots:
            _check(byte, 255, "DMX slot")
        for _ in range(timeout):
            if self.idle():
                break
        else:
            raise TimeoutError("the previous frame did not finish")
        self.host.sm_exec(self.sm, isa.encode_jmp(isa.JMP_ALWAYS, self.frame))
        for byte in [start_code] + slots:
            self.host.put_blocking(self.sm, byte)


class DmxRx:
    """The receiver alone: the levels of every frame with start code 0, one
    at a time, to whoever reads the machine's RX FIFO."""

    def __init__(self, host, sm, prog, pin, clk_hz=40e6, enable=True):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin)
        c.set_in_shift(True, False, 32)
        c.set_clkdiv(clk_hz / 2e6)            # eight ticks a bit
        host.sm_init(sm, c)
        if enable:
            host.set_enabled(1 << sm)

    def levels(self):
        """What has arrived since the last call."""
        out = []
        while not self.host.rx_empty(self.sm):
            out.append(self.host.get(self.sm) >> 24)
        return out


class DmxToLeds:
    """A lighting desk drives an LED strip: `dmx_rx` on machine `sm`, `leds`
    on the next, the first one's RX FIFO linked to the second one's TX FIFO.
    After this constructor the host has nothing more to do.

    Channel 1 of the DMX frame is the first colour byte of the first LED, and
    so on, in the strip's own colour order (green, red, blue for a WS2812).
    A desk sends its slots one after the other, 44 us apart; the strip's line
    is then low for 34 us between two bytes, less than the 50 us after which
    the oldest strips take the frame as finished, and the break before the
    next frame (with its start code, 140 us at least) is that finish. A desk
    that pauses between slots would make a strip latch early."""

    def __init__(self, host, sm, progs, dmx_pin, led_pin, clk_hz=40e6):
        rx = DmxRx(host, sm, progs["dmx_rx"], dmx_pin, clk_hz, enable=False)
        self.rx, tx = rx, sm + 1
        host.load_program(progs["leds"], tx)
        c = SMConfig.for_program(progs["leds"])
        c.set_sideset_pins(led_pin)
        c.set_out_shift(False, True, 8)       # most significant bit first; a byte from the top of each word
        c.set_tx_link()
        c.set_clkdiv(clk_hz / 8e6)            # ten ticks a bit of 1.25 us
        host.sm_init(tx, c)
        host.sm_set_pins(tx, 0, 1 << led_pin)
        host.sm_set_pindirs(tx, 1 << led_pin, 1 << led_pin)
        host.set_enabled((1 << sm) | (1 << tx))
