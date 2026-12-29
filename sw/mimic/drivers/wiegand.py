"""Wiegand, the two wires between a card reader and a door controller: host
drivers for sw/examples/wiegand.pio.

    reader = WiegandReader(host, sm, progs["wiegand_tx"], d0, clk_hz)
    reader.send_card(facility=0x5A, card=0x1234)       # the common 26-bit format

    door = WiegandController(host, sm, progs["wiegand_rx"], d0, clk_hz)
    for facility, card in door.cards():                # None for a card whose parity is wrong
        ...

D1 is the pad after D0.
"""
from .. import isa, regs as R
from ..host import SMConfig, _check


def card26(facility, card):
    """The 26 bits of the common format, first bit first: an even parity bit
    over the first twelve data bits, 8 bits of facility code, 16 of card
    number, an odd parity bit over the last twelve."""
    _check(facility, 255, "Wiegand facility")
    _check(card, 65535, "Wiegand card")
    data = (facility << 16) | card
    bits = [(data >> (23 - k)) & 1 for k in range(24)]
    return [sum(bits[:12]) & 1] + bits + [1 - (sum(bits[12:]) & 1)]


def card34(facility, card):
    """16-bit facility and card, even parity on the first half, odd on the second."""
    if not (0 <= facility <= 0xffff and 0 <= card <= 0xffff):
        raise ValueError("expected two 16-bit fields")
    data = (facility << 16) | card
    bits = [(data >> k) & 1 for k in range(31, -1, -1)]
    return [sum(bits[:16]) & 1] + bits + [1 - (sum(bits[16:]) & 1)]


def _format(bits):
    if bits not in (26, 34):
        raise ValueError("card formats are 26 or 34 bits")
    return card26 if bits == 26 else card34


class WiegandReader:
    def __init__(self, host, sm, prog, d0, clk_hz, tick_us=25, open_drain=False):
        """A pulse is two ticks and a bit forty: 50 microseconds and a
        millisecond with the usual tick. With open_drain=True use external
        pull-ups on two bidirectional pads, starting from reset."""
        self.host, self.sm = host, sm
        if open_drain and not 0 <= d0 < R.N_OE - 1:
            raise ValueError("open drain needs two adjacent bidirectional pads")
        both = 3 << d0
        words = prog
        if open_drain:
            if (host.bus.read(R.PAD_OUT_INV) | host.bus.read(R.PAD_OE_INV)) & both:
                raise ValueError("open drain needs uninverted pads")
            # Each SET now sinks just the lines that used to be driven
            # low. Keep the delay, including the long gap between bits.
            words = list(prog.instructions)
            for level, delay in ((1, 0), (2, 1), (3, 31)):
                original = isa.encode_set(isa.SET_PINS, level, delay)
                if words.count(original) != 1:
                    raise ValueError("open drain needs the stock wiegand_tx program")
                words[words.index(original)] = isa.encode_set(isa.SET_PINDIRS, level ^ 3, delay)
        host.load_program(words, sm)
        c = SMConfig.for_program(prog)
        c.set_set_pins(d0, 2).set_out_shift(False, True, 32)
        c.set_clkdiv(clk_hz * tick_us / 1e6)
        host.sm_init(sm, c)
        if open_drain:
            host.sm_set_pindirs(sm, 0, both)
            host.sm_set_pins(sm, 0, both)
        else:
            host.sm_set_pins(sm, both, both)
            host.sm_set_pindirs(sm, both, both)
        host.set_enabled(1 << sm)

    def send(self, bits):
        """Up to 32 bits or a 34-bit card, the first bit first."""
        bits = list(bits)
        if not 1 <= len(bits) <= 32 and len(bits) != 34:
            raise ValueError("1 to 32 bits or 34 bits")
        for bit in bits:
            _check(bit, 1, "Wiegand bit")
        self.host.put_blocking(self.sm, len(bits) - 1)
        for start in range(0, len(bits), 32):
            chunk = bits[start:start + 32]
            self.host.put_blocking(self.sm, sum(bit << (31 - k) for k, bit in enumerate(chunk)))

    def send_card(self, facility, card, bits=26):
        self.send(_format(bits)(facility, card))


class WiegandController:
    def __init__(self, host, sm, prog, d0, clk_hz, bits=26, tick_us=5):
        """bits: the length of a card; 34-bit cards use two 17-bit pushes.
        The tick has only to be short against a pulse (50 microseconds)."""
        if not 1 <= bits <= 32 and bits != 34:
            raise ValueError("1 to 32 bits or 34 bits")
        self.host, self.sm, self.bits = host, sm, bits
        self._first = None
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(d0).set_jmp_pin(d0).set_in_shift(False, True, 17 if bits == 34 else bits)
        c.set_clkdiv(clk_hz * tick_us / 1e6)
        host.sm_init(sm, c)
        host.set_enabled(1 << sm)

    def read(self):
        """The cards since the last call, each as its bits, first bit first."""
        out = []
        while not self.host.rx_empty(self.sm):
            word = self.host.get(self.sm)
            if self.bits == 34:
                if self._first is None:
                    self._first = word
                    continue
                word = self._first << 17 | word
                self._first = None
            out.append([(word >> (self.bits - 1 - k)) & 1 for k in range(self.bits)])
        return out

    def cards(self):
        """For 26- or 34-bit cards: (facility, card) each, or None where a parity
        bit is wrong."""
        out = []
        encode = _format(self.bits)
        for bits in self.read():
            data = int("".join(map(str, bits[1:-1])), 2)
            good = bits == encode(data >> 16, data & 0xFFFF)
            out.append((data >> 16, data & 0xFFFF) if good else None)
        return out
