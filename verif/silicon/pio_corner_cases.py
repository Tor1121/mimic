# Questions for a real RP2040: corners of PIO where Mimic follows one reading of
# the datasheet. Run on a Raspberry Pi Pico (or any RP2040/RP2350 board, the
# Tiny Tapeout demo board included) with MicroPython:
#
#     mpremote run verif/silicon/pio_corner_cases.py
#
# Nothing needs to be wired. Test D uses GPIO 15 with the internal pull
# resistors; leave that pin unconnected.
#
# Each test prints what the silicon did and what Mimic's model does. A line
# ending in DIFFERENT is a place where the model must change (and the RTL with
# it, through the lockstep test).
#
# STATUS: run by the project's owner on a Raspberry Pi Pico W on December 7,
# 2026. Five of the six answers were the model's. The sixth (an IN with
# autopush that waits on a full RX FIFO while its pin changes) was not; a
# second script, pio_in_stall.py, separated the possible rules, and the model
# and the Verilog were changed to what the chip does (docs/verification.md,
# "A real RP2040"; the Pico's words are replayed by sw/tests/test_silicon.py).

import time
import rp2
from machine import Pin

results = []


def report(name, got, expect, meaning):
    ok = got == expect
    results.append(ok)
    print("%-3s got %-12s mimic %-12s %s   %s" % (
        name, hex(got), hex(expect), "same" if ok else "DIFFERENT", meaning))


def run(prog, words, n_get=1, **kw):
    sm = rp2.StateMachine(0, prog, freq=1_000_000, **kw)
    for w in words:
        sm.put(w)
    sm.active(1)
    time.sleep_ms(20)
    out = [sm.get() for _ in range(n_get) if sm.rx_fifo()]
    sm.active(0)
    return out[0] if out else 0xDEADDEAD


# A. PULL with autopull on, in the middle of a word. Mimic: the rest of the
#    word is discarded and the next word loaded (0x55667788). If PULL is a
#    no-op whenever the OSR is not empty, the answer is 0x00112233.
@rp2.asm_pio(autopull=True, pull_thresh=32, out_shiftdir=rp2.PIO.SHIFT_RIGHT)
def test_a():
    out(x, 8)
    pull()
    mov(isr, osr)
    push()
    label("done")
    jmp("done")


# B. PULL straight after the OSR ran empty and autopull refilled it. Mimic:
#    PULL is a no-op (the datasheet's barrier), so the next byte out is 0xb2.
#    If PULL pulls again, 0xb2 is lost and the answer is 0xc3.
@rp2.asm_pio(autopull=True, pull_thresh=8, out_shiftdir=rp2.PIO.SHIFT_RIGHT)
def test_b():
    out(x, 8)
    pull()
    out(y, 8)
    mov(isr, y)
    push()
    label("done")
    jmp("done")


# C. Is an empty OSR refilled in the background, before any OUT asks for it?
#    Mimic: yes (datasheet 3.5.4.2), so MOV sees the next word, 0xb2.
#    If the refill only happens at the next OUT, MOV sees what was left: 0.
@rp2.asm_pio(autopull=True, pull_thresh=8, out_shiftdir=rp2.PIO.SHIFT_RIGHT)
def test_c():
    out(x, 8)
    nop()
    nop()
    mov(isr, osr)
    push()
    label("done")
    jmp("done")


# D. IN with autopush when the RX FIFO is full: is the pin sampled when the IN
#    first executes, or again when the push finally happens? An RP2040 samples
#    again (first run of this script, 2026-12-07: it printed 0 where the model
#    then said 1). Mimic was changed to do the same; pio_in_stall.py looks at
#    this case more closely.
@rp2.asm_pio(autopush=True, push_thresh=32, in_shiftdir=rp2.PIO.SHIFT_LEFT)
def test_d():
    wrap_target()
    in_(pins, 32)
    wrap()


# F. A 32-bit OUT leaves the OSR all zero.
@rp2.asm_pio(out_shiftdir=rp2.PIO.SHIFT_RIGHT)
def test_f():
    pull()
    out(x, 32)
    mov(isr, osr)
    push()
    label("done")
    jmp("done")


report("A", run(test_a, [0x11223344, 0x55667788]), 0x55667788,
       "pull, autopull on, OSR partly used")
report("B", run(test_b, [0xA1, 0xB2, 0xC3]), 0xB2,
       "pull right after an automatic refill")
report("C", run(test_c, [0xA1, 0xB2]), 0xB2,
       "mov from an OSR that just ran empty")

pin = Pin(15, Pin.IN, Pin.PULL_UP)
sm = rp2.StateMachine(0, test_d, freq=1_000_000, in_base=pin)
sm.active(1)
time.sleep_ms(10)                  # four words pushed, the fifth IN is waiting
pin.init(Pin.IN, Pin.PULL_DOWN)
time.sleep_ms(10)
words = [sm.get() & 1 for _ in range(6)]
sm.active(0)
report("D", words[4], 0, "in + autopush on a full FIFO: the level when the push happens")
report("D'", words[5], 0, "(check: the word after it shows the new level)")

report("F", run(test_f, [0xFFFFFFFF]), 0x0, "OSR after out x, 32")

print("all the same" if all(results) else "at least one difference: see above")
