"""A DCF77 clock that keeps its own time after one host setup.

The signal is the demodulated envelope, high for 100 or 200 ms. Supply
the date and time to announce in the first frame, with Monday = 1. The
clock advances one minute per frame, in fixed standard time. Years
2000..2099, no summer time changes, leap seconds or oscillator correction.

Machine 0 walks the calendar in the store. Machine 1 times the marks
independently. Reserve IRQs 4..7, the CRC unit and store words 0..703.
Leave the store and core bus idle until stop(). Preassemble programs()
for a microcontroller that does not have the assembler.
"""
from .. import isa
from .. import regs as R
from ..host import SMConfig


TIMING = """
.program dcf_marks
; 20 instructions of 32 ticks make a second at 640 ticks/s.
; DATA (4) is the long/short bit. NEXT (5) requests the next bit.
.wrap_target
    mov y, isr           [31]     ; 58, so emit 59 marks
mark:
    set pins, 1          [31]
    nop                  [31]
    mov pins, pins       [31]     ; 100 ms, copy DATA
    irq set 5            [31]
    set pins, 0          [31]     ; 200 ms
    set x, 12            [31]
rest:
    jmp x-- rest         [31]
    jmp y-- mark         [31]
    set x, 17            [31]     ; missing mark, including the reload of Y
gap:
    jmp x-- gap          [31]
.wrap
"""


START = """
.program dcf_start
.side_set 3 opt
; CRC-1 with polynomial x + 1 is parity. The 22 one-bit OUTs of
; day, weekday, month and year have stepped it. Pin 24 says even.
    mov osr, pins
    out x, 1 side 0
    jmp !x odd
    irq clear 4
    jmp parity
odd:
    irq set 4
parity:
    wait 1 irq 5
public first:
    irq clear 4 side 0
    set x, 17                      ; marks 0 to 17 are zero
prefix:
    wait 1 irq 5
    jmp x-- prefix
    irq set 4                      ; 18, standard time
    wait 1 irq 5
    irq clear 4                    ; 19, no leap second
    wait 1 irq 5
    irq set 4                      ; 20, start of the time
    wait 1 irq 5
    irq set 6                      ; advance the minute
    set pins, 15
"""


# Store words 0..5 are indices. The table entry for each index starts
# with the bits to send, then the next index. A zero successor of the
# minute, hour or day carries into the following field via IRQ 6.
FIELD = """
.program dcf_{name}
.side_set 3 opt
    set x, {slot}
    mov isr, x
    push
    pull
    set x, {tag}
    mov isr, x
    in osr, {width}
    push
    pull
    set y, {count} {crc}
bit:
    out x, 1
    jmp !x short_bit
    irq set 4
    jmp ready
short_bit:
    irq clear 4
ready:
    wait 1 irq 5
    jmp y-- bit
{when}
    out y, {width}
    mov isr, !null                ; form a write with bit 26 set
    in null, 7
    set x, {slot}
    in x, 3
    in y, 16
    push
{carry}
done:
    set pins, {page}
"""


# The month entry also says how many days the next month has, and
# whether this is December. There is a separate February every fourth
# year. Day indices are (month length - 28) * 32 + (day - 1).
MONTH_END = """
.program dcf_next_month
.side_set 3 opt
    out y, 2
    mov isr, !null
    in null, 7
    set x, 2
    in x, 3
    in null, 9
    in y, 2
    in null, 5
    push
    out y, 2                      ; nonzero for December
    jmp !y same_year
    set pins, 21
same_year:
    irq clear 6
    set pins, 21
"""


PAGES = ("start", "minute", "hour", "day", "weekday", "month", "next_month", "year")


def programs():
    from ..asm import assemble
    on_carry = "    mov x, status\n    jmp !x done"
    propagate = "    jmp !y done\n    irq clear 6"
    # IRQ 7 tells the weekday that the day advanced even if it did
    # not overflow. A month overflow needs one extra page.
    fields = [
        (0, 1, 6, 8, on_carry, propagate, 16),
        (1, 1, 5, 7, on_carry, propagate, 17),
        (2, 1, 7, 6, on_carry + "\n    irq set 7", propagate, 18),
        (3, 1, 3, 3, "    jmp pin midnight\n    jmp done\nmidnight:\n    irq clear 7", "", 19),
        (4, 6, 6, 5, on_carry, "    set pins, 20", 21),
        (5, 2, 7, 8, on_carry, "", 14),
    ]
    text = TIMING + START + MONTH_END
    for slot, tag, width, bits, when, carry, page in fields:
        text += FIELD.format(name=PAGES[7 if slot == 5 else slot + 1], slot=slot,
                             tag=tag, width=width, count=bits - 1,
                             crc="side 1" if slot == 2 else "",
                             when=when, carry=carry, page=page)
    return assemble(text)


def _days(year, month):
    if month == 2 and year % 4 == 0:
        return 29
    return (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]


def _bcd(n):
    return (n // 10 << 4) | (n % 10)


def _tables():
    for i in range(7):
        yield 8 + i, (i + 1) | ((i + 1) % 7 << 3)
    for base, size, bits in ((32, 24, 6), (64, 60, 7)):
        for i in range(size):
            code = _bcd(i)
            parity = bin(code).count("1") & 1
            yield base + i, code | (parity << bits) | ((i + 1) % size << (bits + 1))
    for days in range(28, 32):
        first = (days - 28) * 32
        for i in range(days):
            nxt = first + i + 1 if i + 1 < days else 0
            yield 128 + first + i, _bcd(i + 1) | (nxt << 6)
    for i in range(100):
        yield 256 + i, _bcd(i) | ((i + 1) % 100 << 8)
    for year in range(4):
        for month in range(1, 13):
            dec = int(month == 12)
            y, m = (year + dec) % 4, month % 12
            nxt = 16 * y + m
            length = _days(y, m + 1) - 28
            yield 384 + 16 * year + month - 1, _bcd(month) | (nxt << 5) | (length << 11) | (dec << 13)


class Dcf77Clock:
    def __init__(self, host, pin, year, month, day, weekday, hour, minute, clk_hz=40_000_000, progs=None):
        if not (2000 <= year <= 2099 and 1 <= month <= 12 and 1 <= day <= _days(year, month)
                and 1 <= weekday <= 7 and 0 <= hour < 24 and 0 <= minute < 60):
            raise ValueError("invalid date or time")
        if not 0 <= pin < 16 or clk_hz % 640 or not 1 <= clk_hz // 640 <= 65535:
            raise ValueError("need an output pad and an integral clock divider for 640 Hz")
        self.host, self.pin = host, pin
        if progs is None:
            progs = programs()
        host.set_enabled(3, False)
        bus = host.bus
        bus.write(R.STORE_PTR, 0)
        for index in (minute, hour, (_days(year, month) - 28) * 32 + day - 1, weekday - 1,
                      (year % 4) * 16 + month - 1, year - 2000):
            bus.write(R.STORE_DATA, index)
        addr = 6
        for i, value in _tables():
            if i != addr:
                bus.write(R.STORE_PTR, i)
            bus.write(R.STORE_DATA, value)
            addr = i + 1
        for page, name in enumerate(PAGES, 14):
            bus.write(R.STORE_PTR, page * 32)
            for word in progs["dcf_" + name].instructions:
                bus.write(R.STORE_DATA, word)

        bus.write(R.IRQ, 0xF0)
        host.crc_config(0, 1, 1)
        p = progs["dcf_start"]
        host.load_program(p, 0)
        c = SMConfig.for_program(p).set_wrap(0, 31)
        c.set_jmp_pin(R.VPIN_IRQ_LSB + 7).set_mov_status(False, 0).set_status_irq(6)
        c.set_set_pins(27, 5).set_sideset_pins(R.VPIN_CRC_LSB).set_crc()
        c.set_in_pins(R.VPIN_CRC_OK).set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
        host.sm_init(0, c, initial_pc=p.public["first"])
        bus.write(R.STREAM_RX, (1 << 31) | (1 << R.STREAM_LOOK_LSB) | (1 << R.STREAM_WRITES_LSB))

        p = progs["dcf_marks"]
        host.load_program(p, 1)
        c = SMConfig.for_program(p).set_in_pins(R.VPIN_IRQ_LSB + 4)
        c.set_set_pins(pin, 1).set_out_pins(pin, 1).set_clkdiv_int_frac(clk_hz // 640)
        host.sm_init(1, c)
        host.sm_set_pins(1, 0, 1 << pin)
        host.sm_set_pindirs(1, 1 << pin, 1 << pin)
        host.put(1, 58)
        host.sm_exec(1, isa.encode_pull())
        host.sm_exec(1, isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_OSR))
        host.enable_in_sync(3)

    def stop(self):
        """Finish any pending page load before releasing the CRC and pad."""
        h = self.host
        h.set_enabled(3, False)
        h.bus.idle(110)
        h.bus.write(R.STREAM_RX, 0)
        # NOP side 0, including when stopped midway through a date.
        h.sm_exec(0, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_Y, ds=16))
        h.bus.write(R.IRQ, 0xF0)
        h.sm_set_pins(1, 0, 1 << self.pin)
        if self.pin < 8:
            h.sm_set_pindirs(1, 0, 1 << self.pin)
