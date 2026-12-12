"""Host drivers for dcf77.pio (held-out round 2).

What the host does for the time signal DCF77, written from the PTB's
description of February 1984 (the English copy kept with the NTP
documentation):

  - `frame()` makes the 59 marks of a minute from a time and a date: the
    BCD digits with the lowest weight first, the three even-parity bits,
    the zone bits, the announcements, the start bit;
  - `Dcf77Tx` loads the transmitter and gives it the seconds, two bits
    each, either word by word from the host or from the chip's store, in
    which case the chip goes on for up to 102 minutes with no host;
  - `Dcf77Rx` loads the receiver and turns the words it pushes back into
    minutes; `parse()` is the reverse of `frame()` and checks the parities.

The description leaves three things open, and the driver does not fill
them in: whether the code sent during a minute names that minute or the
next (the caller says which time a frame is to name), which weekday is
number 1 (the caller gives the number), and what is sent in the second a
leap second adds (`symbols()` takes any list of seconds, so a minute of 61
is a longer list; what goes into it the caller must know from elsewhere).
"""
from mimic.host import SMConfig

CLK_HZ = 40_000_000
TICKS_PER_SECOND = 640          # a tick is 1.5625 ms; [31] is 50 ms
MARKS = 59                      # marks 0 to 58; the 59th second has none
MINUTE_WORD = 0xC5FFFFFF        # what the receiver pushes when a minute of 59 marks has ended

MEZ, MESZ = (0, 1), (1, 0)      # marks 17 and 18: "0,1 = MEZ; 1,0 = MESZ"


def divider(clk_hz=CLK_HZ):
    """The clock divider for a tick of 1.5625 ms: 62500 at 40 MHz."""
    return clk_hz / TICKS_PER_SECOND


def _bcd(value, weights):
    """The bits of `value` for marks of the given weights, in the order of
    the marks (1, 2, 4, 8, 10, 20, ...: the units digit first, each digit
    lowest bit first)."""
    units, tens = value % 10, value // 10
    bits = []
    for w in weights:
        bits.append((units >> (w.bit_length() - 1)) & 1 if w < 10 else (tens >> ((w // 10).bit_length() - 1)) & 1)
    got = sum(w for w, b in zip(weights, bits) if b)
    if got != value:
        raise ValueError("%d cannot be written with the weights %r" % (value, weights))
    return bits


W_MINUTE = (1, 2, 4, 8, 10, 20, 40)
W_HOUR = (1, 2, 4, 8, 10, 20)
W_DAY = (1, 2, 4, 8, 10, 20)
W_WEEKDAY = (1, 2, 4)
W_MONTH = (1, 2, 4, 8, 10)
W_YEAR = (1, 2, 4, 8, 10, 20, 40, 80)


def frame(minute, hour, day, weekday, month, year, zone=MEZ, zone_change=False, leap_second=False,
          backup_antenna=False, reserved=0):
    """The 59 marks of a minute, mark 0 first; 0 is a mark of 0.1 s and 1
    one of 0.2 s.

      mark 0       always 0
      marks 1-14   reserved (`reserved`: 14 bits, mark 1 in bit 0; 0.1 s by default)
      mark 15      0 = the normal antenna, 1 = the backup antenna
      mark 16      1 = a change between MEZ and MESZ is approaching
      marks 17,18  0,1 = MEZ; 1,0 = MESZ
      mark 19      1 = a leap second within the hour
      mark 20      the start bit of the time, always 1
      marks 21-27  minute (1 2 4 8 10 20 40);   mark 28: P1, even parity of 21-28
      marks 29-34  hour (1 2 4 8 10 20);        mark 35: P2, even parity of 29-35
      marks 36-41  day of the month (1 2 4 8 10 20)
      marks 42-44  day of the week (1 2 4)
      marks 45-49  month (1 2 4 8 10)
      marks 50-57  year (1 2 4 8 10 20 40 80);  mark 58: P3, even parity of 36-58
    """
    if not (0 <= minute <= 59 and 0 <= hour <= 23 and 1 <= day <= 31 and 0 <= weekday <= 7
            and 1 <= month <= 12 and 0 <= year <= 99 and 0 <= reserved < 1 << 14):
        raise ValueError("not a time and date the code can carry")
    bits = [0]
    bits += [(reserved >> k) & 1 for k in range(14)]
    bits += [int(backup_antenna), int(zone_change), zone[0], zone[1], int(leap_second), 1]
    m = _bcd(minute, W_MINUTE)
    bits += m + [sum(m) & 1]
    h = _bcd(hour, W_HOUR)
    bits += h + [sum(h) & 1]
    d = _bcd(day, W_DAY) + _bcd(weekday, W_WEEKDAY) + _bcd(month, W_MONTH) + _bcd(year, W_YEAR)
    bits += d + [sum(d) & 1]
    assert len(bits) == MARKS
    return bits


def parse(bits):
    """The reverse of `frame`: a dict of what the 59 marks say, with
    `ok`: mark 0 is 0, the start bit is 1, the zone bits differ and the
    three parities are even."""
    if len(bits) != MARKS:
        raise ValueError("a minute has 59 marks, not %d" % len(bits))

    def num(a, weights):
        return sum(w for w, b in zip(weights, bits[a:]) if b)

    out = dict(
        reserved=sum(b << k for k, b in enumerate(bits[1:15])),
        backup_antenna=bool(bits[15]), zone_change=bool(bits[16]), zone=(bits[17], bits[18]),
        leap_second=bool(bits[19]),
        minute=num(21, W_MINUTE), hour=num(29, W_HOUR), day=num(36, W_DAY), weekday=num(42, W_WEEKDAY),
        month=num(45, W_MONTH), year=num(50, W_YEAR))
    out["parity"] = (sum(bits[21:29]) % 2 == 0, sum(bits[29:36]) % 2 == 0, sum(bits[36:59]) % 2 == 0)
    out["ok"] = bits[0] == 0 and bits[20] == 1 and bits[17] != bits[18] and all(out["parity"])
    return out


def symbols(bits):
    """The seconds of a minute as the transmitter takes them: (1, 0) for a
    mark of 0.1 s, (1, 1) for one of 0.2 s, and (0, 0), no mark, for the
    59th second."""
    return [(1, b) for b in bits] + [(0, 0)]


def words(seconds, per_word):
    """Pack seconds into FIFO words, `per_word` to a word, the first second
    in the lowest two bits (the program shifts right). The number of
    seconds must fill the words: a minute of 60 does with 15 (four words of
    30 bits, for the host) and with 6 (ten words of 12 bits, which fit the
    store's 16-bit words)."""
    if len(seconds) % per_word:
        raise ValueError("%d seconds do not fill words of %d" % (len(seconds), per_word))
    out = []
    for i in range(0, len(seconds), per_word):
        w = 0
        for k, (a, b) in enumerate(seconds[i:i + per_word]):
            w |= (a | b << 1) << (2 * k)
        out.append(w)
    return out


class Dcf77Tx:
    """The transmitter on machine `sm`, the signal on `pin` (high during a
    mark). `per_word`: seconds in a FIFO word, 15 when the host feeds the
    queue and 6 when the store does. `clkdiv`: only for a model that runs at
    another clock than the chip's 40 MHz (the test does: a minute at 40 MHz
    is 2.4 thousand million clocks)."""

    def __init__(self, host, sm, prog, pin, clk_hz=CLK_HZ, per_word=15, clkdiv=None):
        self.host, self.sm, self.per_word = host, sm, per_word
        c = SMConfig.for_program(prog)
        c.set_out_pins(pin, 1).set_set_pins(pin, 1)
        c.set_out_shift(True, True, 2 * per_word)          # right: the first second in the lowest bits; autopull
        c.set_fifo_join("tx")                              # eight words: two minutes from the host in hand
        c.set_clkdiv(divider(clk_hz) if clkdiv is None else clkdiv)
        host.load_program(prog, sm)
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, 1 << pin)                  # full carrier until the first second
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def room(self):
        """Words the queue will take now."""
        return 8 - self.host.tx_level(self.sm)

    def send_seconds(self, seconds):
        """Queue seconds as `symbols()` gives them; they must fill words.
        False, and nothing queued, if the queue has no room for all."""
        w = words(seconds, self.per_word)
        if self.room() < len(w):
            return False
        for x in w:
            self.host.put(self.sm, x)
        return True

    def send(self, bits):
        """Queue one minute (59 marks and the second without one)."""
        return self.send_seconds(symbols(bits))

    def play_from_store(self, minutes, addr=0, lead=()):
        """Write the minutes into the store from `addr` and let the store
        feed the queue: ten words a minute, so 102 minutes fill it. The
        host is not needed again until they have been sent. `lead`: seconds
        to send before the first minute (the end of the minute before, so
        that a receiver finds the missing mark). Returns the number of
        words."""
        if self.per_word != 6:
            raise ValueError("the store's words are 16 bits: per_word must be 6")
        w = words(list(lead), 6) + [x for bits in minutes for x in words(symbols(bits), 6)]
        if addr + len(w) > 1024:
            raise ValueError("the store has 1,024 words")
        self.host.store_write(addr, w)
        self.host.stream_tx(self.sm, addr, len(w))
        return len(w)


class Dcf77Rx:
    """The receiver on machine `sm`, the demodulated signal on `pin`."""

    def __init__(self, host, sm, prog, pin, clk_hz=CLK_HZ, clkdiv=None):
        self.host, self.sm = host, sm
        self.words = []
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin)
        c.set_in_shift(True, True, 31)                     # right; autopush at 31, so a word of marks has bit 0 clear
        c.set_fifo_join("rx")                              # eight words: two minutes in hand
        c.set_watchdog(prog.public["minute"], 10)          # 1,024 ticks = 1.6 s without a mark
        c.set_clkdiv(divider(clk_hz) if clkdiv is None else clkdiv)
        host.load_program(prog, sm)
        host.sm_init(sm, c)
        host.set_enabled(1 << sm)

    def poll(self):
        """Read what the receiver has pushed. Returns the minutes that are
        complete: 59 marks each, as a list of bits. A stretch between two
        missing marks that had more or fewer than 59 marks (the stretch
        before the first one, or a minute in which a mark was lost or
        added on the way) is thrown away."""
        out = []
        while not self.host.rx_empty(self.sm):
            w = self.host.get(self.sm)
            if not w & 1:                                  # a word of marks
                self.words.append(w)
                continue
            if w == MINUTE_WORD and len(self.words) == 2:
                first, rest = self.words
                out.append([(first >> (1 + k)) & 1 for k in range(31)] + [(rest >> (4 + k)) & 1 for k in range(28)])
            self.words = []
        return out
