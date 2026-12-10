"""XY2-100 on Mimic: what the host does. Programs in xy2-100.pio.

Two roles:

`Controller`: the chip drives CLOCK, SYNC and up to three data lines (X, Y,
Z), one machine a line, and reads STATUS on the fourth machine.

`Head`: the chip in the scan head's place. CLOCK and SYNC come in; up to
three machines read a data line each and the fourth sends STATUS.

The host builds whole 20-bit words (header, position, parity) and checks
the words it gets: the programs move bits and keep time, nothing else.
"""
import pathlib
import sys

_SW = pathlib.Path(__file__).resolve().parents[4] / "sw"
if str(_SW) not in sys.path:
    sys.path.insert(0, str(_SW))

from mimic.asm import assemble            # noqa: E402
from mimic.host import SMConfig           # noqa: E402

PIO = pathlib.Path(__file__).with_name("xy2-100.pio")
WORD_BITS = 20


def programs(text=None):
    return assemble(PIO.read_text() if text is None else text)


# ---- the words ---------------------------------------------------------------
def parity(bits19):
    """The 20th bit: makes the number of ones in the word even."""
    return bin(bits19).count("1") & 1


def position_word(pos):
    """A 16-bit position as the 20 bits on the wire, first bit at bit 19:
    0 0 1, the position most significant bit first, even parity."""
    if not 0 <= pos <= 0xFFFF:
        raise ValueError("a position is 16 bits")
    w = (0b001 << 16) | pos
    return (w << 1) | parity(w)


def word_position(word):
    """The position in a 20-bit word, or None if the header or the parity
    is wrong."""
    if word >> 17 != 0b001 or bin(word).count("1") & 1:
        return None
    return (word >> 1) & 0xFFFF


def tx_word(word):
    """A 20-bit word as xy2_100_tx wants it: at the top, and its first bit
    once more in bit 0."""
    return (word << 12) | (word >> 19)


# ---- the controller ------------------------------------------------------------
class Controller:
    """`pins_data`: the data pins, one machine each from machine 0 (X, Y, Z).
    CLOCK is `pin_clk` and SYNC the pin after it. `pin_status`: where STATUS
    comes in (machine 3), or None. CLOCK is clk_hz / (2 * divider)."""

    STATUS_SM = 3

    FLAG = 4                                   # the IRQ flag of the `together` programs

    def __init__(self, host, progs, pin_clk=8, pins_data=(10, 11), pin_status=None,
                 clk_hz=40e6, bit_hz=2e6, first=0x8000, together=False):
        """`together`: the lines take their new words at the same word
        boundary (xy2_100_tx_lead on the last line, xy2_100_tx_follow on
        the others); `send` must then be given every line, every time."""
        self.host = host
        self.n = len(pins_data)
        self.together = together
        if not 1 <= self.n <= 3:
            raise ValueError("one to three data lines")
        div = clk_hz / (2 * bit_hz)
        if div != int(div):
            raise ValueError("the three machines must tick together: whole dividers only")
        self.bit_hz = clk_hz / (2 * div)
        sms = list(range(self.n))
        if together:
            which = [progs["xy2_100_tx_follow"]] * (self.n - 1) + [progs["xy2_100_tx_lead"]]
            host.load_program(which[0], sms[:-1])
            host.load_program(which[-1], sms[-1])
        else:
            which = [progs["xy2_100_tx"]] * self.n
            host.load_program(which[0], sms)                     # one load, all the data machines
        for sm, pin, tx in zip(sms, pins_data, which):
            c = SMConfig.for_program(tx)
            c.set_out_pins(pin, 1).set_sideset_pins(pin_clk)     # every machine writes the same CLOCK and SYNC
            c.set_out_shift(False, False, 32)                    # shift left: first bit at the top
            c.set_fifo_join("tx")                                # eight positions of slack
            c.set_clkdiv(div)
            if together:
                c.set_jmp_pin(16 + self.FLAG)                    # the followers' look at the flag
                c.set_mov_status(False, 1)                       # the leader's look at its TX FIFO
            host.sm_init(sm, c, initial_pc=tx.public["start"])
            host.put(sm, tx_word(position_word(first)))          # the first word: something valid to repeat
        mask = (3 << pin_clk) | sum(1 << p for p in pins_data)
        host.sm_set_pins(0, 0, mask)                             # everything low before the first clock
        host.sm_set_pindirs(0, mask, mask)
        run = (1 << self.n) - 1
        self.status = pin_status is not None
        if self.status:
            st = progs["xy2_100_status"]
            host.load_program(st, self.STATUS_SM)
            c = SMConfig.for_program(st)
            c.set_in_pins(pin_status)
            c.set_in_shift(False, False, 32)
            c.set_fifo_join("rx")
            c.set_clkdiv(div)
            # The transmitters start on the tick where CLOCK is low before
            # bit 1 (their `pull`). Starting this machine on its last
            # instruction puts its `in` on every tick where CLOCK falls; the
            # price is one word of one bit, which is thrown away here.
            host.sm_init(self.STATUS_SM, c, initial_pc=st.wrap)
            run |= 1 << self.STATUS_SM
            self._junk = True
        host.enable_in_sync(run)

    def send(self, *positions):
        """One position for each data line (None: leave that line as it is).
        Each machine takes its new word at the next word boundary. The
        lines are written one after the other, so a boundary can fall
        between two writes: the head then gets the new X one word before
        the new Y, unless the controller was made with `together`. Then
        the last line's write is what lets all of them go, and every line
        must be given."""
        if self.together and (len(positions) != self.n or None in positions):
            raise ValueError("with `together`, a position for every line")
        for sm, pos in enumerate(positions):
            if pos is not None:
                self.host.put_blocking(sm, tx_word(position_word(pos)))

    def send_word(self, sm, word):
        """Any 20 bits on one line (the 18-bit formats, or a word that is
        wrong on purpose)."""
        self.host.put_blocking(sm, tx_word(word & 0xFFFFF))

    def read_status(self):
        """The 20-bit STATUS words collected since the last call."""
        out = []
        while not self.host.rx_empty(self.STATUS_SM):
            w = self.host.get(self.STATUS_SM)
            if self._junk:
                self._junk = False
                continue
            out.append(w & 0xFFFFF)
        return out


# ---- the scan head ---------------------------------------------------------------
class Head:
    """`pin_sync`: where SYNC comes in; CLOCK is on the pin after it.
    `pins_data`: the data lines, one machine each from machine 0.
    `pin_status`: STATUS out (machine 3), or None."""

    STATUS_SM = 3

    def __init__(self, host, progs, pin_sync=0, pins_data=(2, 3), pin_status=None, first_status=0):
        self.host = host
        self.n = len(pins_data)
        rx = progs["xy2_100_head_rx"]
        sms = list(range(self.n))
        host.load_program(rx, sms)
        for sm, pin in zip(sms, pins_data):
            c = SMConfig.for_program(rx)
            c.set_in_pins(pin).set_jmp_pin(pin_sync)
            c.set_in_shift(False, False, 32)
            c.set_fifo_join("rx")
            host.sm_init(sm, c)
        run = (1 << self.n) - 1
        if pin_status is not None:
            st = progs["xy2_100_head_status"]
            host.load_program(st, self.STATUS_SM)
            c = SMConfig.for_program(st)
            c.set_out_pins(pin_status, 1).set_jmp_pin(pin_sync)
            c.set_out_shift(False, False, 32)
            c.set_fifo_join("tx")
            host.sm_init(self.STATUS_SM, c)
            host.put(self.STATUS_SM, first_status << 12)
            host.sm_set_pins(self.STATUS_SM, 0, 1 << pin_status)
            host.sm_set_pindirs(self.STATUS_SM, 1 << pin_status, 1 << pin_status)
            run |= 1 << self.STATUS_SM
        host.enable_in_sync(run)

    def set_status(self, word):
        self.host.put_blocking(self.STATUS_SM, (word & 0xFFFFF) << 12)

    def words(self, sm):
        """The 20-bit words machine `sm` has collected, as received."""
        out = []
        while not self.host.rx_empty(sm):
            out.append(self.host.get(sm) & 0xFFFFF)
        return out

    def positions(self, sm):
        """The same, decoded: a position, or None for a word whose header or
        parity is wrong."""
        return [word_position(w) for w in self.words(sm)]
