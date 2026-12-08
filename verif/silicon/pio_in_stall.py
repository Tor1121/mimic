# Run on a Raspberry Pi Pico (RP2040) with MicroPython:
#
#     mpremote run verif/silicon/pio_in_stall.py
#
# Nothing needs to be wired. GPIO 15 is moved by its internal pull resistors.
#
# pio_corner_cases.py, test D, showed that the real chip and the model differ
# when an IN with autopush finds the RX FIFO full. This script asks what the
# real chip does instead. An IN that cannot push waits. When room appears,
# which pin level is in the word?
#
#   rule 1  the level when the IN first ran (what the model does today)
#   rule 2  the level when the push finally happens: the IN is run again on
#           every clock of the wait, each time from the same state
#   rule 3  the IN shifts again on every clock of the wait, so older bits of
#           the word are pushed out by new samples
#
# Each test fills the FIFO with the pin at one level, changes the level while
# the fifth IN waits, then reads six words.
import time

import rp2
from machine import Pin


@rp2.asm_pio(autopush=True, push_thresh=32, in_shiftdir=rp2.PIO.SHIFT_LEFT)
def whole_word():
    wrap_target()
    in_(pins, 32)
    wrap()


@rp2.asm_pio(autopush=True, push_thresh=32, in_shiftdir=rp2.PIO.SHIFT_LEFT)
def last_byte():
    wrap_target()
    in_(null, 24)          # 24 zero bits, then
    in_(pins, 8)           # eight pins: this is the IN that pushes, and waits
    wrap()


def take(program, first, then):
    """Six words: the FIFO fills with the pin at `first`; the level becomes
    `then` while the fifth IN waits."""
    pull = {0: Pin.PULL_DOWN, 1: Pin.PULL_UP}
    pin = Pin(15, Pin.IN, pull[first])
    time.sleep_ms(5)
    sm = rp2.StateMachine(0, program, freq=1_000_000, in_base=pin)
    sm.active(1)
    time.sleep_ms(10)      # four words pushed; the fifth IN is waiting
    pin.init(Pin.IN, pull[then])
    time.sleep_ms(10)
    words = [sm.get() for _ in range(6)]
    sm.active(0)
    return words


def show(name, words, bits):
    """Only GPIO 15 is known: it is bit 0 of every sample of the pins."""
    print("%-22s %s   GPIO 15 in each word: %s"
          % (name, " ".join("%08x" % w for w in words), " ".join(str(w & 1) for w in words)))
    return [[(w >> b) & 1 for b in bits] for w in words]


print("whole word (in pins, 32)")
for first, then in ((1, 0), (0, 1)):
    got = show("  pin %d, then %d" % (first, then), take(whole_word, first, then), [0])
    fifth = got[4][0]
    ok = [g[0] for g in got[:4]] == [first] * 4 and got[5][0] == then
    print("    fifth word has the %s level%s"
          % ("FIRST (rule 1)" if fifth == first else "LATER (rule 2 or 3)",
             "" if ok else "   BUT the other words are not as expected: look at them"))

print("last byte (in null, 24 / in pins, 8)")
for first, then in ((0, 1), (1, 0)):
    got = show("  pin %d, then %d" % (first, then), take(last_byte, first, then), [0, 8, 16, 24])
    fifth = got[4]
    if fifth[0] == first:
        said = "FIRST level in the low byte (rule 1)"
    elif fifth[1:] == [0, 0, 0]:
        said = "LATER level in the low byte, the 24 zero bits kept (rule 2)"
    else:
        said = "LATER level, and the upper bytes are samples too: bits 8, 16, 24 = %r (rule 3)" % fifth[1:]
    print("    fifth word: " + said)
