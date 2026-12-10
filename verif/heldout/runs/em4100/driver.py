"""EM4100 read-only contactless identification chip: what the host does for
the programs in em4100.pio.

    card = Em4100Tag(host, sm, progs["em4100_tag"], pin, clk_hz)
    card.present(nibbles)        # ten 4-bit values: the 40 data bits, in the order they are sent
    ...                          # the pad now repeats the 64 bits for ever; the host has nothing to do
    card.present(other)          # another card, from its first bit
    card.remove()                # out of the field: the pad at rest

The host's whole part is: load the program, five settings, two words. The
64 bits then live in the machine's own registers (see em4100.pio).

Also here: `Em4100FieldTag` (the card timed by the field on a pin),
`Em4100Tag(..., biphase=True)` and `(..., psk=True)` for the other two
versions of the card, and the other side: `Em4100Reader`, which gives the
host the cards it hears, and `Em4100Field`, the carrier for a coil driver.

The pad is the data sheet's "modulator control". The data sheet counts all
times in periods of the reader's field; here they are counted from the
chip's clock, for a field of `coil_hz` (125 kHz unless told otherwise).
"""
from mimic import isa, regs as R
from mimic.host import SMConfig

TICKS_PER_BIT = 16


def frame(nibbles, psk=False):
    """The 64 bits of the data sheet's memory array, first bit first, from
    its 40 data bits given as ten 4-bit values D0..D9 (each most significant
    bit first: D00 is bit 3 of the first value):

        nine header bits, all 1
        ten rows:  D_n0 D_n1 D_n2 D_n3 P_n     P_n: even parity of the row
        last row:  PC0 PC1 PC2 PC3 S0          PC_k: even parity of column k; S0 = 0

    The first two rows (eight bits) are the version or customer number,
    the other eight rows the 32-bit identification.

    `psk`: the memory of the PSK version, of which the data sheet says:
    "programmed with odd parity for P0 and P1 [...]. The parity bits from P2
    to P9 are even. The column parity PC0 to PC3 are calculated including
    the version bits and are even parity bits."""
    nibbles = list(nibbles)
    if len(nibbles) != 10 or any(not 0 <= n <= 15 for n in nibbles):
        raise ValueError("ten values of four bits")
    bits = [1] * 9
    for r, n in enumerate(nibbles):
        row = [(n >> (3 - k)) & 1 for k in range(4)]
        bits += row + [(sum(row) + (psk and r < 2)) & 1]
    for k in range(4):
        bits.append(sum((n >> (3 - k)) & 1 for n in nibbles) & 1)
    bits.append(0)
    assert len(bits) == 64
    return bits


def words(bits):
    """64 bits as the two words the programs take: first bit at the top of
    the first word."""
    v = int("".join(map(str, bits)), 2)
    return v >> 32, v & 0xFFFFFFFF


def divider(clk_hz, coil_hz=125_000, periods_per_bit=64):
    """Clocks per tick: a bit is `periods_per_bit` periods of the field and
    sixteen ticks. 40 MHz, 125 kHz, 64 periods: 1,280 clocks."""
    return clk_hz * periods_per_bit / (coil_hz * TICKS_PER_BIT)


class Em4100Tag:
    """The Manchester version (`em4100_tag`); with `biphase=True` and the
    program `em4100_biphase`, the bi-phase version; with `psk=True` and
    `em4100_psk`, the PSK version (16 periods a bit, whatever
    `periods_per_bit` says). `pin`: a bidirectional pad (0 to 7) for
    bi-phase and PSK, which read back what they drive; any of 0 to 15 for
    Manchester. `invert`: turn the pad over (PAD_OUT_INV), for a
    modulator switch that closes on the other level."""

    def __init__(self, host, sm, prog, pin, clk_hz, coil_hz=125_000, periods_per_bit=64,
                 invert=False, biphase=False, psk=False, div=None):
        if periods_per_bit not in (64, 32):
            raise ValueError("the Manchester and bi-phase versions have 64 or 32 periods a bit")
        self.host, self.sm, self.pin, self.load, self.psk = host, sm, pin, prog.public["load"], psk
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)                  # wrap, and for Manchester the side-set
        if psk and div is None:
            div = clk_hz / (8 * coil_hz)                # `em4100_psk`: a tick is an eighth of a period
        if biphase or psk:
            c.set_out_pins(pin, 1).set_in_pins(pin)     # `mov pins, !pins`: read the pad, write it turned over
        else:
            c.set_sideset_pins(pin)
        c.set_out_shift(False, False, 32)               # first bit at the top; `!osre` after 32
        c.set_clkdiv(div if div is not None else divider(clk_hz, coil_hz, periods_per_bit))
        inv = host.bus.read(R.PAD_OUT_INV) & ~(1 << pin)
        host.bus.write(R.PAD_OUT_INV, inv | (int(invert) << pin))
        host.sm_init(sm, c, initial_pc=self.load)
        host.sm_set_pins(sm, 0, 1 << pin)               # at rest: the latch low
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)                       # it waits in `pull` for the two words

    def present(self, nibbles):
        """Send this card from now on, beginning with its first header bit."""
        self.present_bits(frame(nibbles, self.psk))

    def present_bits(self, bits):
        """The same for 64 bits as they are (a test's wrong card, say)."""
        hi, lo = words(bits)
        h, sm = self.host, self.sm
        if h.bus.read(R.sm_reg(sm, R.SM_ADDR)) != self.load or not h.tx_empty(sm):
            self.remove()
        h.put(sm, hi)
        h.put(sm, lo)

    def remove(self):
        """Stop: the machine back to `load` with empty FIFOs, the pad at rest."""
        h, sm = self.host, self.sm
        h.set_enabled(1 << sm, False)
        h.sm_clear_fifos(sm)
        h.sm_restart(1 << sm)
        h.sm_exec(sm, isa.encode_jmp(isa.JMP_ALWAYS, self.load))
        h.sm_set_pins(sm, 0, 1 << self.pin)
        h.set_enabled(1 << sm)


# ---- the other side ---------------------------------------------------------------
def card_of(bits55):
    """The ten 4-bit values of a card from the 55 bits after its header, or
    None if a row parity, a column parity or the stop bit is wrong."""
    rows = [bits55[5 * r:5 * r + 5] for r in range(11)]
    if any(sum(row) & 1 for row in rows[:10]) or rows[10][4]:
        return None
    if any((sum(row[k] for row in rows[:10]) ^ rows[10][k]) & 1 for k in range(4)):
        return None
    return [int("".join(map(str, row[:4])), 2) for row in rows[:10]]


class Em4100Reader:
    """`em4100_reader` on machine `sm`, listening on `pin` to the level a
    reader's front end makes of the card's modulation. `invert`: the front
    end gives the opposite level (PAD_IN_INV)."""

    def __init__(self, host, sm, prog, pin, clk_hz, coil_hz=125_000, periods_per_bit=64, invert=False, div=None):
        self.host, self.sm, self.start = host, sm, prog.public["start"]
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(False, False, 32)
        c.set_watchdog(prog.public["lost"], 6)            # two bit times without a change: no card
        c.set_clkdiv(div if div is not None else clk_hz * periods_per_bit / (coil_hz * 32))
        inv = host.bus.read(R.PAD_IN_INV) & ~(1 << pin)
        host.bus.write(R.PAD_IN_INV, inv | (int(invert) << pin))
        host.sm_init(sm, c, initial_pc=self.start)
        host.set_enabled(1 << sm)

    def forget(self):
        """Drop what has been read and begin the hunt for a header again."""
        h, sm = self.host, self.sm
        h.set_enabled(1 << sm, False)
        h.sm_clear_fifos(sm)
        h.sm_restart(1 << sm)
        h.sm_exec(sm, isa.encode_jmp(isa.JMP_ALWAYS, self.start))
        h.set_enabled(1 << sm)

    def cards(self):
        """What has arrived since the last call: for each 64 bits that began
        with a header, the ten values, or None where a parity or the stop
        bit was wrong. The FIFO holds two cards; with it full the machine
        waits and the card it then takes up again may be a None."""
        out = []
        while self.host.rx_level(self.sm) >= 2:
            last, first = self.host.get(self.sm), self.host.get(self.sm)
            v = (first << 23) | (last & 0x7FFFFF)
            out.append(card_of([(v >> (54 - k)) & 1 for k in range(55)]))
        return out

    def read(self, wait, tries=6):
        """One card, read twice alike. `wait()` lets time pass (a card's
        length or so); None if no card came in `tries` waits."""
        self.forget()
        seen = None
        for _ in range(tries):
            wait()
            for card in self.cards():
                if card is not None and card == seen:
                    return card
                seen = card
        return None


class Em4100Field:
    """`em4100_field`: the carrier for the reader's coil driver."""

    def __init__(self, host, sm, prog, pin, clk_hz, coil_hz=125_000):
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_sideset_pins(pin).set_clkdiv(clk_hz / (2 * coil_hz))
        host.sm_init(sm, c)
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)


class Em4100FieldTag(Em4100Tag):
    """`em4100_tag_field`: the Manchester card that takes its time from the
    field, as the real one does. `pin`: the modulator control, a
    bidirectional pad; `field_pin`: the field as a square wave.
    `periods_per_bit`: 64 or 32."""

    def __init__(self, host, sm, prog, pin, field_pin, periods_per_bit=64, invert=False):
        if periods_per_bit not in (64, 32):
            raise ValueError("64 or 32 periods a bit")
        self.host, self.sm, self.pin, self.load, self.psk = host, sm, pin, prog.public["load"], False
        full, half = isa.encode_set(isa.SET_Y, 31), isa.encode_set(isa.SET_Y, periods_per_bit // 2 - 1)
        assert list(prog.instructions).count(full) == 2     # the two counts of periods: 32, or 16 written in their place
        host.load_program([half if w == full else w for w in prog.instructions], sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(pin, 1).set_in_pins(pin).set_jmp_pin(field_pin)
        c.set_out_shift(False, False, 32).set_clkdiv(1)
        inv = host.bus.read(R.PAD_OUT_INV) & ~(1 << pin)
        host.bus.write(R.PAD_OUT_INV, inv | (int(invert) << pin))
        host.sm_init(sm, c, initial_pc=self.load)
        host.sm_set_pins(sm, 0, 1 << pin)
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)
