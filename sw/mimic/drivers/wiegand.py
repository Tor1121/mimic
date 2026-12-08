"""Wiegand, the two wires between a card reader and a door controller: host
drivers for sw/examples/wiegand.pio.

    reader = WiegandReader(host, sm, progs["wiegand_tx"], d0, clk_hz)
    reader.send_card(facility=0x5A, card=0x1234)       # the common 26-bit format

    door = WiegandController(host, sm, progs["wiegand_rx"], d0, clk_hz)
    for facility, card in door.cards():                # None for a card whose parity is wrong
        ...

D1 is the pad after D0.
"""
from ..host import SMConfig


def card26(facility, card):
    """The 26 bits of the common format, first bit first: an even parity bit
    over the first twelve data bits, 8 bits of facility code, 16 of card
    number, an odd parity bit over the last twelve."""
    data = ((facility & 0xFF) << 16) | (card & 0xFFFF)
    bits = [(data >> (23 - k)) & 1 for k in range(24)]
    return [sum(bits[:12]) & 1] + bits + [1 - (sum(bits[12:]) & 1)]


class WiegandReader:
    def __init__(self, host, sm, prog, d0, clk_hz, tick_us=25):
        """A pulse is two ticks and a bit forty: 50 microseconds and a
        millisecond with the usual tick."""
        self.host, self.sm = host, sm
        both = 3 << d0
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_set_pins(d0, 2).set_out_shift(False, True, 32)
        c.set_clkdiv(clk_hz * tick_us / 1e6)
        host.sm_init(sm, c)
        host.sm_set_pins(sm, both, both)                  # both lines rest high
        host.sm_set_pindirs(sm, both, both)
        host.set_enabled(1 << sm)

    def send(self, bits):
        """Up to 32 bits, the first one first."""
        bits = list(bits)
        if not 1 <= len(bits) <= 32:
            raise ValueError("1 to 32 bits")
        self.host.put_blocking(self.sm, len(bits) - 1)
        self.host.put_blocking(self.sm, sum(bit << (31 - k) for k, bit in enumerate(bits)))

    def send_card(self, facility, card):
        self.send(card26(facility, card))


class WiegandController:
    def __init__(self, host, sm, prog, d0, clk_hz, bits=26, tick_us=5):
        """bits: the length of a card; a word in the RX FIFO is one card.
        The tick has only to be short against a pulse (50 microseconds)."""
        self.host, self.sm, self.bits = host, sm, bits
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(d0).set_jmp_pin(d0).set_in_shift(False, True, bits)
        c.set_clkdiv(clk_hz * tick_us / 1e6)
        host.sm_init(sm, c)
        host.set_enabled(1 << sm)

    def read(self):
        """The cards since the last call, each as its bits, first bit first."""
        out = []
        while not self.host.rx_empty(self.sm):
            word = self.host.get(self.sm)
            out.append([(word >> (self.bits - 1 - k)) & 1 for k in range(self.bits)])
        return out

    def cards(self):
        """For 26-bit cards: (facility, card) each, or None where a parity
        bit is wrong."""
        out = []
        for bits in self.read():
            data = int("".join(map(str, bits[1:25])), 2)
            good = bits == card26(data >> 16, data & 0xFFFF)
            out.append((data >> 16, data & 0xFFFF) if good else None)
        return out
