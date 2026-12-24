"""Three parts at once, for a film: a knob, a display and an LED stick
(docs/parts-tests.md, "Three parts at once").

All four machines run, each with a different program in its own memory:

    0  st7789_lcd           the display
    1  ws2812               the LED stick
    2  strip_return         what leaves the stick's far end
    3  quadrature_encoder   the knob

The knob moves a bar on the display and a light on the stick. While the
display is being filled from the store, the stick gets its next frame from
machine 1's own queue, so both wires are busy at the same time.
"""
from mimic import regs as R

import parts_lib as lib
from parts_light import Display, Strip
from parts_sensors import Encoder

CYAN, BLACK = 2, 7                                  # places in the display's palette


def video(host, log, clk_hz, size=(240, 240), scl_hz=3000000, leds=8, steps_per_led=8, seconds=60, turns=2,
          frames=50):
    if leds > 9:
        raise ValueError("at most nine LEDs: a frame has to fit in the machine's queue")
    lcd = Display(host, 0, clk_hz, size, scl_hz)
    lcd.start()
    if not lcd.answers(log):
        return False
    wide, high = size
    lcd.fill(0, wide, 0, high, BLACK)
    lcd.show()
    stick = Strip(host, 1, 2, clk_hz, leds)
    dial = Encoder(host, 3, clk_hz)
    lib.sleep_ms(5)
    start = dial.count()
    span = steps_per_led * leds
    log("Turn the knob to and fro. %d s." % seconds)
    sent = right = both = 0
    drawn = moved = 0
    least = most = 0
    late = lib.Until(seconds * 1000)
    while not late.over() and (moved < turns * span or sent < frames):
        at = dial.count() - start
        moved += abs(at - most) if at > most else abs(at - least) if at < least else 0
        least, most = min(least, at), max(most, at)
        place = at % span
        bar = (place + 1) * wide // span
        mark = (sent & 255, place & 255, 0xA5)
        lit = place // steps_per_led
        colours = [(0, 24, 24) if k == lit else (2, 0, 2) for k in range(leds)] + [mark]
        a, b = min(drawn, bar), max(drawn, bar)
        if b > a:
            colour = CYAN if bar > drawn else BLACK
            lcd.begin(a, b, 0, high)
            stick.prepare(colours)
            left = lcd.feed((b - a) * high, colour)
            stick.go()
            both += host.bus.read(R.STREAM_TX) >> 31
            lcd.finish(left, colour)
            drawn = bar
        else:
            stick.send(colours)
        lib.sleep_ms(1)
        got = stick.came_back()
        sent += 1
        right += got[:1] == [mark[1] << 16 | mark[0] << 8 | mark[2]] and not any(got[1:])
    answers = lcd.answers(log)
    turned = moved >= turns * span
    ok = answers and turned and sent >= frames and right == sent
    log("three parts: the knob moved %d steps (at least %d), %d of %d stick frames came back right (at least %d), "
        "%d of them while pixels were on their way: %s"
        % (moved, turns * span, right, sent, frames, both, lib.verdict(ok)))
    return ok
