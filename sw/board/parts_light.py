"""An ST7789 display and a WS2812B LED strip (docs/parts-tests.md).

A picture alone proves little to a script, so each part has to answer. The
display returns its own identity and a register we have just written. The
strip returns, at its data output, exactly the colours that were meant for
LEDs beyond its last one.
"""
from mimic import regs as R

import parts_lib as lib
import parts_programs
import pico_examples

SDA, SCL, DC, CS, RST = 7, 12, 13, 14, 15           # the display's wires
LEDS, LEDS_BACK = 8, 11                             # the strip's data input, and its data output

BLOCK = 96                                          # store words for each of eight colours
STRIP_AT = 8 * BLOCK                                # and above them a frame for a long strip

BLACK, WHITE, RED, GREEN, BLUE, YELLOW, CYAN, MAGENTA = (
    0x0000, 0xFFFF, 0xF800, 0x07E0, 0x001F, 0xFFE0, 0x07FF, 0xF81F)
PALETTE = (WHITE, YELLOW, CYAN, GREEN, MAGENTA, RED, BLUE, BLACK)


class Display:
    """One machine: Raspberry Pi's st7789_lcd to write, lcd_read to ask."""

    def __init__(self, host, sm, clk_hz, size=(240, 320), scl_hz=3000000):
        self.host, self.sm, self.size = host, sm, size
        self.div, self.read_div = clk_hz / (2 * scl_hz), clk_hz / 4000000       # 1 MHz to read
        self.bits = 0
        lib.drive(host, sm, {SCL: 0, DC: 1, CS: 1, RST: 1, SDA: 0})

    def pins(self, **levels):
        """Set control pins while this display's machine stands still."""
        names = {"dc": DC, "cs": CS, "rst": RST}
        mask = value = 0
        for name in levels:
            mask |= 1 << names[name]
            value |= levels[name] << names[name]
        self.host.set_enabled(1 << self.sm, False)
        self.host.sm_set_pins(self.sm, value, mask)
        if self.bits:
            self.host.set_enabled(1 << self.sm)

    def _writer(self, bits):
        """The writing program, taking 8 or 32 bits from each word."""
        if self.bits != bits:
            lib.machine(self.host, self.sm, pico_examples.st7789_lcd, out_pins=(SDA, 1), sideset_pins=(SCL,),
                        out_shift=(False, True, bits), fifo_join=("tx",), clkdiv=(max(1, self.div),))
            self.host.sm_set_pindirs(self.sm, 1 << SDA, 1 << SDA)
            self.bits = bits

    def command(self, code, data=b"", more=False):
        """A command byte with D/C low, its data with D/C high. `more`:
        leave the display selected, pixels follow."""
        self._writer(8)
        self.pins(dc=0, cs=0)
        self.host.put(self.sm, code << 24)
        lib.stalled(self.host, self.sm)
        self.pins(dc=1)
        for byte in data:
            self.host.put_blocking(self.sm, byte << 24)
        if data:
            lib.stalled(self.host, self.sm)
        if not more:
            self.pins(cs=1)

    def ask(self, code, bits):
        """The answer to a read command, `bits` long (with the empty clock
        that the long answers have in front)."""
        self.host.set_enabled(1 << self.sm, False)
        self.bits = 0
        lib.machine(self.host, self.sm, parts_programs.lcd_read, out_pins=(SDA, 1), set_pins=(SDA, 1),
                    in_pins=(SDA,), sideset_pins=(SCL,), out_shift=(False, False, 32),
                    in_shift=(False, False, 32), clkdiv=(max(4, self.read_div),))
        self.bits = 1                               # (a running program that is not the writer)
        self.pins(dc=0, cs=0)
        self.host.put(self.sm, code << 24 | (bits - 1) << 16)
        value = self.host.get_blocking(self.sm)
        self.pins(cs=1)
        return value

    def start(self):
        """Reset and switch on: Raspberry Pi's example does the same steps."""
        self.pins(rst=0)
        lib.sleep_ms(10)
        self.pins(rst=1)
        lib.sleep_ms(130)
        self.command(0x11)                          # out of sleep
        lib.sleep_ms(130)
        self.command(0x3A, b"\x55")                 # 16 bits a pixel
        self.command(0x36, b"\x00")                 # rows from the top, columns from the left
        self.command(0x21)                          # these panels show the inverse
        self.command(0x13)
        for k, colour in enumerate(PALETTE):
            lib.store_write(self.host, k * BLOCK, [colour] * BLOCK)

    def show(self):
        self.command(0x29)

    def begin(self, x0, x1, y0, y1):
        """Choose a rectangle for the pixels that follow. x1 and y1 are the
        first column and row that do not belong to it."""
        self.command(0x2A, bytes([x0 >> 8, x0 & 255, (x1 - 1) >> 8, (x1 - 1) & 255]))
        self.command(0x2B, bytes([y0 >> 8, y0 & 255, (y1 - 1) >> 8, (y1 - 1) & 255]))
        self.command(0x2C, more=True)
        self._writer(32)

    def feed(self, pixels, colour):
        """Start up to 96 pixels of a PALETTE colour from the store and
        return how many are left. The chip sends them by itself."""
        n = min((pixels + 1) // 2, BLOCK // 2)      # (an odd one too many lands on the first, in the same colour)
        lib.store_send(self.host, self.sm, colour * BLOCK, n)
        return max(0, pixels - 2 * n)

    def fill(self, x0, x1, y0, y1, colour):
        if x1 <= x0 or y1 <= y0:
            return
        self.begin(x0, x1, y0, y1)
        self.finish((x1 - x0) * (y1 - y0), colour)

    def finish(self, left, colour):
        lib.store_sent(self.host)
        while left:
            left = self.feed(left, colour)
            lib.store_sent(self.host)
        lib.stalled(self.host, self.sm)
        self.pins(cs=1)

    def bars(self):
        wide, high = self.size
        for k in range(8):
            self.fill(k * wide // 8, (k + 1) * wide // 8, 0, high, k)

    def answers(self, log):
        """What a script can know about a display: is there a controller
        that says the same identity three times and keeps what it is told?"""
        names = [self.ask(0x04, 25) & 0xFFFFFF for _ in range(3)]
        good = names[0] == names[1] == names[2] and names[0] not in (0, 0xFFFFFF)
        log("display identity: %s%s: %s" % (" ".join("%06x" % n for n in names),
                                            ", an ST7789 as in the data sheet" if names[0] == 0x858552 else "",
                                            lib.verdict(good)))
        for value in (0xA8, 0x54, 0x00):            # scan direction: every bit of it once 1 and once 0
            self.command(0x36, bytes([value]))
            back = self.ask(0x0B, 8)
            log("display register: wrote %02x, read %02x: %s" % (value, back, lib.verdict(back == value)))
            good = good and back == value
        if not good:
            log("Display readback failed. If the image is visible, record picture only.")
        return good


def display(host, log, clk_hz, size=(240, 320), scl_hz=3000000):
    lcd = Display(host, 0, clk_hz, size, scl_hz)
    lcd.start()
    ok = lcd.answers(log)
    lcd.bars()
    lcd.show()
    log("Look at the display: eight bars, white yellow cyan green magenta red blue black.")
    log("Write down what you see. A script cannot see it, and PASS does not cover it.")
    return ok


class Strip:
    """Raspberry Pi's ws2812 on one machine, strip_return on another."""

    def __init__(self, host, sm, back_sm, clk_hz, leds=8):
        self.host, self.sm, self.back_sm, self.leds = host, sm, back_sm, leds
        div = clk_hz / 8000000                      # ten ticks a bit at 800 kbit/s
        lib.drive(host, sm, {LEDS: 0})
        lib.machine(host, back_sm, parts_programs.strip_return, enable=False, in_pins=(LEDS_BACK,),
                    in_shift=(False, True, 24), fifo_join=("rx",), clkdiv=(div,))
        lib.machine(host, sm, pico_examples.ws2812, enable=False, sideset_pins=(LEDS,),
                    out_shift=(False, True, 32), fifo_join=("tx",), clkdiv=(div,))

    def prepare(self, colours):
        """(red, green, blue) for each LED. 24-bit colours are packed into
        32-bit words. Up to eight words wait in the machine's queue before it
        starts, more come from the store: a pause between two LEDs would end
        the frame, and the Pico is too slow to fill in as they go."""
        host, sm, both = self.host, self.sm, 1 << self.sm | 1 << self.back_sm
        bits = n = 0
        words = []
        for r, g, b in colours:
            bits, n = bits << 24 | g << 16 | r << 8 | b, n + 24
            while n >= 32:
                n -= 32
                words.append(bits >> n)
                bits &= (1 << n) - 1
        if n:
            words.append(bits << (32 - n))
        host.set_enabled(both, False)
        host.sm_restart(both)                       # forgets what is left of the last frame
        for k in (sm, self.back_sm):
            host.sm_clear_fifos(k)
            host.sm_exec(k, 0)                      # jmp 0
        if len(words) <= 8:
            for w in words:
                host.put(sm, w)
        else:
            halves = []
            for w in words:
                halves += [w & 0xFFFF, w >> 16]
            lib.store_write(host, STRIP_AT, halves)
            lib.store_send(host, sm, STRIP_AT, len(words))

    def go(self):
        self.host.set_enabled(1 << self.sm | 1 << self.back_sm)

    def send(self, colours):
        self.prepare(colours)
        self.go()

    def came_back(self):
        """The colours that left the last LED, as 24-bit words (green, red,
        blue)."""
        words = []
        while not self.host.rx_empty(self.back_sm):
            words.append(self.host.get(self.back_sm))
        return words


MARKS = ((0x5A, 0xA5, 0x3C), (0x01, 0x80, 0xFF), (0xFF, 0x00, 0x01), (0x12, 0x34, 0x56), (0x80, 0x01, 0x7E))


def strip(host, log, clk_hz, leds=8, look_ms=300):
    line = Strip(host, 0, 1, clk_hz, leds)
    ok = True
    for k, mark in enumerate(MARKS):
        dim = [((20, 0, 0), (0, 20, 0), (0, 0, 20))[(i + k) % 3] for i in range(leds)]
        line.send(dim + [mark])
        lib.sleep_ms(2 + leds // 16)
        got = line.came_back()
        want = mark[1] << 16 | mark[0] << 8 | mark[2]
        good = got[:1] == [want] and not any(got[1:])       # (filling up the last word can add zeros)
        log("%d colours for %d LEDs: %s came back, expected %06x: %s"
            % (leds + 1, leds, " ".join("%06x" % w for w in got) or "nothing", want, lib.verdict(good)))
        ok = ok and good
        lib.sleep_ms(look_ms)
    line.send([(0, 20, 0)] * leds)
    lib.sleep_ms(2 + leds // 16)
    got = [w for w in line.came_back() if w]        # (a frame that is no whole number of words ends in a few zeros)
    log("%d colours for %d LEDs: %s came back, expected nothing: %s"
        % (leds, leds, " ".join("%06x" % w for w in got) or "nothing", lib.verdict(not got)))
    log("Look at the strip: every LED is dim green now.")
    return ok and not got
