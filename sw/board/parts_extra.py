"""PCM5102 audio converter, LAN8720 network chip, HD44780 text display,
APA102 LED strip and PS/2 keyboard (docs/parts-tests.md, "If time is left")."""
import math

from mimic import isa, regs as R

import parts_lib as lib
import parts_programs

I2S_BCK, I2S_LRCK, I2S_DIN = 12, 13, 14
MDC, MDIO = 12, 3
APA_DATA, APA_CLOCK, APA_BACK = 8, 9, 13            # what comes back: data on input 13, clock on 14
PS2_DATA = 2                                        # the clock is pad 3


# ---- PCM5102 ------------------------------------------------------------------

def pico_adc(count, period_us):
    """`count` samples of the converter's output from the Pico's ADC0."""
    import time
    from array import array
    from machine import ADC
    adc, out = ADC(26), array("H", [0] * count)
    due = time.ticks_us()
    for k in range(count):
        while time.ticks_diff(time.ticks_us(), due) < 0:
            pass
        out[k] = adc.read_u16()
        due = time.ticks_add(due, period_us)
    return out


def strength(samples, hz, rate):
    """How much of one frequency there is, as an amplitude."""
    mean = sum(samples) / len(samples)
    re = im = 0.0
    for k, v in enumerate(samples):
        angle = 2 * math.pi * hz * k / rate
        re += (v - mean) * math.cos(angle)
        im += (v - mean) * math.sin(angle)
    return 2 * math.sqrt(re * re + im * im) / len(samples)


def tone(host, sm, samples, clk_hz, rate):
    """Start a machine that plays the store's 1,024 samples round and round,
    backwards, without the host."""
    lib.store_write(host, 0, samples)
    lib.drive(host, sm, {I2S_BCK: 0, I2S_LRCK: 0, I2S_DIN: 0})
    lib.machine(host, sm, parts_programs.i2s_tone, enable=False, out_pins=(I2S_DIN, 1), sideset_pins=(I2S_BCK,),
                out_shift=(False, True, 16), in_shift=(False, False, 32), clkdiv=(clk_hz / (192 * rate),))
    host.sm_exec(sm, isa.encode_set(isa.SET_X, 14))
    host.bus.write(R.STREAM_RX, 1 << 31 | 1 << R.STREAM_LOOK_LSB | sm << 28)
    host.put(sm, 0)
    host.put(sm, 0)
    host.set_enabled(1 << sm)


def sound(host, log, clk_hz, adc=pico_adc, rate=48000, listen_ms=1500):
    """A 750 Hz tone, measured by the Pico at the converter's analog output.
    The converter gets only bits; a voltage that swings 750 times a second
    has to be its own work. Then another tone, and silence."""
    results = []
    for hz, loud in ((750, 4096), (1500, 4096), (0, 0)):
        turns = hz * 1024 // rate
        tone(host, 0, [int(loud * math.sin(2 * math.pi * turns * k / 1024)) & 0xFFFF for k in range(1024)], clk_hz, rate)
        lib.sleep_ms(listen_ms)
        samples = adc(400, 125)                     # 50 ms at 8 kHz
        results.append((strength(samples, 750, 8000), strength(samples, 1500, 8000)))
        host.set_enabled(1, False)
        host.bus.write(R.STREAM_RX, 0)
        log("sound: sent %d Hz, the Pico measures %d at 750 Hz and %d at 1500 Hz" % ((hz,) + results[-1]))
    (a, a2), (b, b2), (c, c2) = results
    ok = min(a, b2) >= 1000 and min(a, b2) >= 10 * max(a2, b, c, c2)
    log("sound: each tone at least 1000, and ten times what is there without it: %s" % lib.verdict(ok))
    return ok


# ---- LAN8720 ------------------------------------------------------------------

def phy(host, log, clk_hz, rounds=100):
    """The chip's identity, and a register that keeps what is written."""
    from mimic.drivers.mdio import Mdio
    bus = Mdio(host, 0, parts_programs.mdio, MDC, MDIO, clk_hz)
    found = []
    for address in range(32):
        try:
            found.append((address, bus.read(address, 2), bus.read(address, 3)))
        except OSError:
            pass
    log("MDIO: %s" % (", ".join("address %d is %04x %04x" % f for f in found) or "nobody answers"))
    if len(found) != 1:
        return False
    address, high, low = found[0]
    ok = high == 0x0007 and low & 0xFFF0 == 0xC0F0
    log("LAN8720 identity 0007 c0fx: %s" % lib.verdict(ok))
    kept, wrong = bus.read(address, 4), 0
    for k in range(rounds):
        value = 0x0001 | (k * 73 & 0xD) << 5        # what it offers a partner; the selector stays 1
        bus.write(address, 4, value)
        wrong += bus.read(address, 4) != value
    bus.write(address, 4, kept)
    log("LAN8720 register 4: %d of %d values came back wrong: %s" % (wrong, rounds, lib.verdict(not wrong)))
    return ok and not wrong


# ---- HD44780 --------------------------------------------------------------------

def text(host, log, clk_hz, lines=("Mimic", "reads this back")):
    """Two lines of text, then the display's own memory read back."""
    from mimic.drivers.hd44780 import Lcd
    lcd = Lcd(host, 0, parts_programs.lcd_host, 0, clk_hz)
    lcd.initialize()
    ok = True
    for row, line in enumerate(lines):
        lcd.write(0x80 | 0x40 * row, data=False)
        for c in line:
            lcd.write(ord(c))
    for row, line in enumerate(lines):
        lcd.write(0x80 | 0x40 * row, data=False)
        got = ""
        for _ in line:
            lcd.nibble(48, lcd.delay, read=True)    # RS and R/W high: data from its memory
            lcd.nibble(48, read=True)
            got += chr(host.get_blocking(0) << 4 | host.get_blocking(0))
            lcd.delay = 12
        log("display line %d: wrote %r, read %r: %s" % (row + 1, line, got, lib.verdict(got == line)))
        ok = ok and got == line
    log("Look at the display: the same two lines.")
    return ok


# ---- APA102 -----------------------------------------------------------------------

def apa102(host, log, clk_hz, leds=8, clock=100000):
    """As for the WS2812: the frame for an LED that is not there comes out
    at the far end, after one empty frame for each LED that is."""
    import pico_examples
    lib.drive(host, 0, {APA_DATA: 0, APA_CLOCK: 0})
    lib.machine(host, 1, pico_examples.clocked_input, in_pins=(APA_BACK,), in_shift=(False, True, 32),
                fifo_join=("rx",))
    lib.machine(host, 0, pico_examples.apa102_mini, out_pins=(APA_DATA, 1), sideset_pins=(APA_CLOCK,),
                out_shift=(False, True, 32), clkdiv=(clk_hz / (2 * clock),))
    mark = 0xE55AA53C                               # three ones, brightness 5, blue, green, red
    dim = [0xE1200000, 0xE1002000, 0xE1000020]
    back = words = 0
    for word in [0] + [dim[k % 3] for k in range(leds)] + [mark, 0, 0]:
        host.put_blocking(0, word)
        while not host.rx_empty(1):
            back, words = back << 32 | host.get(1), words + 1
    lib.stalled(host, 0)
    while not host.rx_empty(1):
        back, words = back << 32 | host.get(1), words + 1
    before = 32 * words - (len(bin(back)) - 2) if back else 32 * words
    after = 32 * words - before - 32
    got = back >> after if back and after >= 0 else 0
    ok = got == mark and abs(before - 32 * (leds + 1)) <= 1
    log("APA102: after %d zeros came %08x, expected %d (one more or less is fine) and %08x: %s"
        % (before, got, 32 * (leds + 1), mark, lib.verdict(ok)))
    return ok


# ---- PS/2 keyboard ---------------------------------------------------------------

KEYS = {0x3A: "M", 0x43: "I", 0x21: "C"}


def keyboard(host, log, clk_hz, word="MIMIC", seconds=40):
    """Type a word. Every byte has a parity bit, and all of them must be right."""
    import programs
    from mimic.drivers.ps2 import Ps2Host
    keys = Ps2Host(host, 0, programs.ps2_rx, PS2_DATA, clk_hz, watchdog_log2=8, tick_hz=1000000)
    log("Type %s, one key at a time. %d s." % (word, seconds))
    typed, damaged, released = "", 0, False
    late = lib.Until(seconds * 1000)
    while len(typed) < len(word) and not late.over():
        for byte in keys.read():
            if byte is None:
                damaged += 1
            elif byte == 0xF0:
                released = True                     # the next byte names a key that was let go
            else:
                if not released:
                    typed += KEYS.get(byte, "" if byte == 0xAA else "?")
                released = False
    ok = typed == word and not damaged
    log("keyboard: typed %s, %d bytes with wrong parity: %s" % (typed or "nothing", damaged, lib.verdict(ok)))
    return ok
