"""Host driver for ir_irmp.pio: infrared remote-control frames, as the
output of a receiver module (rests high, low during a burst), or with a
second machine as the current of the LED (bursts of carrier).

    tx = IrTx(host, sm, progs, pin, clk_hz)
    tx.send("NEC", address=0x12ED, command=0x34)
    tx.send("NEC", 0x12ED, 0x34, repeat=True)      # the key is still held
    tx.send("SIRCS", address=0x01, command=0x15, times=3)
    tx.send("RC5", address=5, command=0x35)
    tx.send("RC5", address=5, command=0x75)        # a command of 7 bits: RC5X

    IrCarrier(host, sm2, progs["ir_carrier"], led_pin, pin, clk_hz)    # the same, as light
    rx = IrPdistRx(host, sm3, progs["ir_pdist_rx"], in_pin, clk_hz)    # the other direction
    for word in rx.poll(): ...

What the host does: load one of five programs (which one depends on the
code's family), set the clock divider to the code's time unit, and write
the frame into the TX FIFO as one stream of bits: the lengths (of the
start, of the data, of the dark time the program keeps after the frame),
then the data bits in the order they go out. Every time on the line is
made by the program.

All layouts and times are from the tables of
https://www.mikrocontroller.net/articles/IRMP_-_english
"""
from mimic import regs as R
from mimic.host import SMConfig


def lsb_first(value, n):
    if not 0 <= value < 1 << n:
        raise ValueError("%d does not fit in %d bits" % (value, n))
    return [(value >> k) & 1 for k in range(n)]


def msb_first(value, n):
    if not 0 <= value < 1 << n:
        raise ValueError("%d does not fit in %d bits" % (value, n))
    return [(value >> k) & 1 for k in range(n - 1, -1, -1)]


def words(bits):
    """A stream of bits as FIFO words for an OSR that shifts right."""
    return [sum(b << k for k, b in enumerate(bits[i:i + 32])) for i in range(0, len(bits), 32)]


# ---- frames: the data bits of each code, in the order they are sent ----------
def nec_bits(address, command):
    """16 bits of address (plain NEC: 8 and their complement; extended NEC:
    16 of address), 8 of command, the 8 complemented. LSB first."""
    return lsb_first(address, 16) + lsb_first(command & 0xFF, 8) + lsb_first(~command & 0xFF, 8)


def nec42_bits(address, command):
    """13 bits of address, the 13 complemented, 8 of command, the 8
    complemented. LSB first."""
    return (lsb_first(address, 13) + lsb_first(~address & 0x1FFF, 13)
            + lsb_first(command & 0xFF, 8) + lsb_first(~command & 0xFF, 8))


def samsung32_bits(address, command):
    """16 bits of address, 16 of command. LSB first."""
    return lsb_first(address, 16) + lsb_first(command, 16)


def matsushita_bits(address, command, customer=0):
    """6 bits of customer, 6 of command, 12 of address. LSB first."""
    return lsb_first(customer, 6) + lsb_first(command, 6) + lsb_first(address, 12)


def samsung48_bits(address, command):
    """16 bits of address, then 32 of command: 8 bits, the 8 complemented,
    8 more, those complemented. LSB first. `command` is 16 bits here, its
    low byte sent first."""
    lo, hi = command & 0xFF, (command >> 8) & 0xFF
    return (lsb_first(address, 16) + lsb_first(lo, 8) + lsb_first(~lo & 0xFF, 8)
            + lsb_first(hi, 8) + lsb_first(~hi & 0xFF, 8))


def technics_bits(address, command):
    """11 bits of command and the 11 complemented; no address. LSB first."""
    return lsb_first(command, 11) + lsb_first(~command & 0x7FF, 11)


def jvc_bits(address, command):
    """4 bits of address, 12 of command. LSB first (as NEC, whose start and
    unit it has; the part of the article's table with JVC's bit order was
    not read)."""
    return lsb_first(address, 4) + lsb_first(command, 12)


def vincent_bits(address, command):
    """16 bits of address, 8 of command, the 8 again. MSB first (the article
    puts a question mark there). Its pause for a 1 is 1540 us in the table
    and three units, 1650 us, here."""
    return msb_first(address, 16) + msb_first(command, 8) * 2


def sircs_bits(address, command, extra=0, extra_bits=0):
    """7 bits of command, 5 of address, up to 8 more. LSB first."""
    return lsb_first(command, 7) + lsb_first(address, 5) + lsb_first(extra, extra_bits)


def rc5_bits(address, command, toggle=0):
    """Two start bits (ones), a toggle bit, 5 bits of address, 6 of
    command. MSB first. RC5X: a command of 7 bits, whose top bit goes
    complemented in the place of the second start bit."""
    return [1, ~(command >> 6) & 1, toggle & 1] + msb_first(address, 5) + msb_first(command & 0x3F, 6)


def speaker_bits(address, command):
    """The start bit (the shape of a 0), 10 bits of command, the stop bit
    (a pulse of one unit: the shape of a 0, whose pause is the dark time
    after the frame). MSB first."""
    return [0] + msb_first(command, 10) + [0]


def rc6_bits(address, command, toggle=0):
    """The start bit (1), three mode bits (000), the toggle bit, 8 bits of
    address, 8 of command. MSB first."""
    return [1, 0, 0, 0, toggle & 1] + msb_first(address, 8) + msb_first(command, 8)


# ---- the codes -------------------------------------------------------------------
# program, time unit in microseconds, ticks per unit, (start pulse, start
# pause) in microseconds, dark time after a frame in milliseconds, bits.
# SIRCS: a remote control sends every frame three times, 25 ms apart; that
# is `send(..., times=3)`. SPEAKER: twice, 38 ms apart. The unit of SPEAKER
# is a quarter of its bit (440 + 1250 us).
PROTOCOLS = {
    "NEC":        ("ir_pdist", 560, 2, (9000, 4500), 40, nec_bits),
    "NEC42":      ("ir_pdist", 560, 2, (9000, 4500), 40, nec42_bits),
    "SAMSUNG32":  ("ir_pdist", 550, 2, (4500, 4500), 47, samsung32_bits),
    "MATSUSHITA": ("ir_pdist", 872, 2, (3488, 3488), 40, matsushita_bits),
    "SAMSUNG48":  ("ir_pdist", 550, 2, (4500, 4500), 45, samsung48_bits),
    "TECHNICS":   ("ir_pdist", 872, 2, (3488, 3488), 40, technics_bits),
    "JVC":        ("ir_pdist", 560, 2, (9000, 4500), 40, jvc_bits),
    "VINCENT":    ("ir_pdist", 550, 2, (2500, 4600), 40, vincent_bits),
    "SIRCS":      ("ir_pwidth", 600, 2, None, 25, sircs_bits),
    "RC5":        ("ir_biphase", 889, 4, None, 90, rc5_bits),
    "SPEAKER":    ("ir_pdwidth", 422.5, 2, None, 38, speaker_bits),
    "RC6":        ("ir_rc6", 444, 4, None, 90, rc6_bits),

}
NEC_REPEAT_START = (9000, 2250)         # NEC's key-repeat frame: this start, no bits, the stop bit
CARRIER_HZ = 38000


class IrTx:
    """One machine, one pad: the line of a receiver module."""

    def __init__(self, host, sm, progs, pin, clk_hz):
        self.host, self.sm, self.progs, self.pin, self.clk_hz = host, sm, progs, pin, clk_hz
        self.loaded = None

    def _use(self, name, unit_us, ticks):
        """Load the program of this family and set the tick; the line
        stays high meanwhile."""
        if self.loaded == (name, unit_us):
            return
        h, sm, pin = self.host, self.sm, self.pin
        if self.loaded is not None:
            self.wait_idle()
        prog = self.progs[name]
        h.set_enabled(1 << sm, False)
        h.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_sideset_pins(pin).set_out_pins(pin, 1)
        c.set_out_shift(True, True, 32)                     # shift right, autopull
        c.set_fifo_join("tx")
        c.set_clkdiv(self.clk_hz * unit_us * 1e-6 / ticks)
        h.sm_init(sm, c)
        h.sm_set_pins(sm, 1 << pin, 1 << pin)               # at rest: high
        h.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        h.set_enabled(1 << sm)
        self.loaded = (name, unit_us)
        self.tick_us = unit_us / ticks

    def idle(self):
        """Waiting in its first instruction with nothing to send."""
        h, sm = self.host, self.sm
        osr_count = (h.bus.read(R.sm_reg(sm, R.SM_DBG_STATE)) >> 8) & 0x3F
        return h.tx_empty(sm) and h.bus.read(R.sm_reg(sm, R.SM_ADDR)) == 0 and osr_count != 0

    def wait_idle(self, timeout=10_000_000):
        for _ in range(timeout):
            if self.idle():
                return
        raise TimeoutError("the frame before did not end")

    def stream(self, protocol, address, command, repeat=False, gap_ms=None, **more):
        """The FIFO words of one frame."""
        name, unit_us, ticks, start, gap, bits_of = PROTOCOLS[protocol]
        tick = unit_us / ticks
        bits = bits_of(address, command, **more)
        gap_units = max(1, min(256, round((gap if gap_ms is None else gap_ms) * 1000 / tick / 8)))
        if name == "ir_pdist":
            if repeat:
                if protocol != "NEC":
                    raise ValueError("only NEC has a key-repeat frame of its own")
                start, bits = NEC_REPEAT_START, []
            pulse, pause = (round(t / tick) for t in start)
            head = (lsb_first(pulse - 1, 8) + lsb_first(pause - 5, 8) + lsb_first(len(bits), 8)
                    + lsb_first(gap_units - 1, 8))
        elif name == "ir_rc6":
            head = lsb_first(gap_units - 1, 8)              # the program knows the lengths
        else:
            head = lsb_first(len(bits) - 1, 8) + lsb_first(gap_units - 1, 8)
        return words(head + bits)

    def send(self, protocol, address, command, times=1, **more):
        """Queue a frame (`times` times over). Returns at once: the program
        keeps the times, and the dark time between two frames, by itself."""
        name, unit_us, ticks = PROTOCOLS[protocol][:3]
        self._use(name, unit_us, ticks)
        for _ in range(times):
            for w in self.stream(protocol, address, command, **more):
                self.host.put_blocking(self.sm, w)


class IrCarrier:
    """A second machine that turns the line of an IrTx into the current of
    an infrared LED: pulses of carrier while the line is low. `line_pin` is
    the pad the IrTx drives (the chip reads its own pad back)."""

    def __init__(self, host, sm, prog, led_pin, line_pin, clk_hz, carrier_hz=CARRIER_HZ):
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_set_pins(led_pin, 1).set_jmp_pin(line_pin)
        c.set_clkdiv(clk_hz / (4 * carrier_hz))
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, 1 << led_pin)               # the LED off
        host.sm_set_pindirs(sm, 1 << led_pin, 1 << led_pin)
        host.set_enabled(1 << sm)


class IrPdistRx:
    """The chip behind a receiver module: 32-bit pulse-distance frames
    (NEC, SAMSUNG32) as words."""

    def __init__(self, host, sm, prog, pin, clk_hz, unit_us=560):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(True, True, 32)
        c.set_watchdog(prog.public["start"], 9)
        c.set_clkdiv(clk_hz * unit_us * 1e-6 / 16)
        host.sm_init(sm, c, initial_pc=prog.public["start"])
        host.set_enabled(1 << sm)

    def poll(self):
        """The frames that have arrived since the last call, each a word
        with the first bit sent in bit 0."""
        out = []
        while not self.host.rx_empty(self.sm):
            out.append(self.host.get(self.sm))
        return out

    @staticmethod
    def nec(word):
        """(address, command) of a word that is an NEC frame, else None."""
        command, check = (word >> 16) & 0xFF, (word >> 24) & 0xFF
        return (word & 0xFFFF, command) if command ^ check == 0xFF else None
