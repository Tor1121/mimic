# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_13.py
# or all batches with    python3 verif/silicon/pico_random.py run <port>
import sys
import time

import rp2
from machine import Pin

ON_A_PICO = sys.implementation.name == "micropython"
CASES = []


def one(k, prog, level, x0, y0, tx, want, text):
    pin = Pin(15, Pin.IN, Pin.PULL_UP if level else Pin.PULL_DOWN)
    time.sleep_ms(2)
    sm = rp2.StateMachine(0, prog, freq=1000000, in_base=pin, jmp_pin=pin)
    for init in ("set(x, %d)" % x0, "set(y, %d)" % y0, "mov(isr, null)", "mov(osr, null)", "out(null, 32)"):
        sm.exec(init)
    for word in tx:
        sm.put(word)
    sm.active(1)
    time.sleep_ms(3)
    rx = []
    while sm.rx_fifo() and len(rx) < 40:
        rx.append(sm.get())
        time.sleep_ms(1)
    sm.active(0)
    got = {"rx": rx, "tx_left": sm.tx_fifo()}
    for name, read in (("isr", None), ("x", "mov(isr, x)"), ("y", "mov(isr, y)"), ("osr", "mov(isr, osr)")):
        if read:
            sm.exec(read)
        sm.exec("push(noblock)")
        got[name] = sm.get() if sm.rx_fifo() else None
    rp2.PIO(0).remove_program(prog)                # or the chip's 32 words of program memory fill up
    bad = [key for key in ("rx", "isr", "x", "y", "osr", "tx_left") if got[key] != want[key]]
    if not bad:
        print("same %d" % k)
        return 0
    for key in bad:
        print("DIFFERENT %d %s chip=%r model=%r" % (k, key, got[key], want[key]))
    print("   case %d: pin %d, x %d, y %d, tx %r" % (k, level, x0, y0, tx))
    for line in text.split("|"):
        print("      " + line)
    return 1


@rp2.asm_pio(autopush=False, push_thresh=5, autopull=True, pull_thresh=5, in_shiftdir=1, out_shiftdir=1)
def p260():
    out(null, 3)[1]
    in_(isr, 31)
    out(y, 4)
    mov(y, y)[3]
    set(x, 31)
    label("done")
    jmp("done")

CASES.append((260, p260, 1, 1, 27, [3110898623, 2779096485], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 31, 'y': 7, 'osr': 2779096485}, 'autopush 0 at 5, autopull 1 at 5, in shifts right, out shifts right|    out null, 3 [1]|    in isr, 31|    out y, 4|    mov y, y [3]|    set x, 31|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p261():
    pull()[3]
    out(x, 32)[3]
    jmp(not_x, "l5")[1]
    out(null, 32)[1]
    mov(y, null)
    label("l5")
    mov(x, x)
    mov(x, osr)[3]
    mov(x, y)[3]
    label("done")
    jmp("done")

CASES.append((261, p261, 1, 3, 31, [2147483649], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 1 at 31, autopull 0 at 32, in shifts right, out shifts left|    pull block [3]|    out x, 32 [3]|    jmp !x l5 [1]|    out null, 32 [1]|    mov y, null|l5:|    mov x, x|    mov x, osr [3]|    mov x, y [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p262():
    in_(isr, 8)[3]
    jmp(x_dec, "l4")
    mov(y, x)
    jmp(not_x, "l6")
    label("l4")
    mov(isr, reverse(y))
    pull()
    label("l6")
    in_(null, 1)
    label("done")
    jmp("done")

CASES.append((262, p262, 0, 13, 24, [2769311020, 0], {'rx': [], 'tx_left': 1, 'isr': 805306368, 'x': 12, 'y': 24, 'osr': 2769311020}, 'autopush 0 at 1, autopull 1 at 32, in shifts left, out shifts left|    in isr, 8 [3]|    jmp x-- l4|    mov y, x|    jmp !x l6|l4:|    mov isr, ::y|    pull block|l6:|    in null, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p263():
    set(y, 25)[1]
    out(y, 8)
    in_(pins, 1)
    pull(noblock)[1]
    out(x, 32)
    in_(x, 1)
    jmp(y_dec, "l9")
    mov(x, isr)
    out(x, 16)
    label("l9")
    in_(y, 32)[1]
    label("done")
    jmp("done")

CASES.append((263, p263, 1, 22, 31, [1103265297, 2779096485], {'rx': [], 'tx_left': 0, 'isr': 64, 'x': 2779096485, 'y': 64, 'osr': 0}, 'autopush 0 at 32, autopull 1 at 16, in shifts left, out shifts left|    set y, 25 [1]|    out y, 8|    in pins, 1|    pull noblock [1]|    out x, 32|    in x, 1|    jmp y-- l9|    mov x, isr|    out x, 16|l9:|    in y, 32 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=0)
def p264():
    in_(y, 1)[1]
    mov(osr, invert(y))[3]
    in_(null, 3)[1]
    mov(y, x)
    set(x, 23)[1]
    mov(y, x)[1]
    in_(isr, 8)[3]
    push()
    in_(osr, 32)
    mov(osr, reverse(x))[3]
    in_(pins, 1)[3]
    push(iffull)[3]
    push(noblock)
    label("done")
    jmp("done")

CASES.append((264, p264, 1, 11, 17, [2779096485, 4294967295, 2147483649], {'rx': [1048576, 4294967278, 2147483648], 'tx_left': 3, 'isr': 0, 'x': 23, 'y': 23, 'osr': 3892314112}, 'autopush 1 at 31, autopull 0 at 1, in shifts right, out shifts left|    in y, 1 [1]|    mov osr, ~y [3]|    in null, 3 [1]|    mov y, x|    set x, 23 [1]|    mov y, x [1]|    in isr, 8 [3]|    push block|    in osr, 32|    mov osr, ::x [3]|    in pins, 1 [3]|    push iffull block [3]|    push noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p265():
    mov(y, invert(x))[3]
    wait(0, gpio, 15)
    pull(ifempty, noblock)
    push(noblock)
    out(null, 7)
    pull(noblock)
    pull(noblock)
    mov(x, invert(osr))
    pull()[3]
    in_(x, 32)
    label("done")
    jmp("done")

CASES.append((265, p265, 0, 16, 3, [2779096485, 2779096485], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 4294967279, 'y': 4294967279, 'osr': 16}, 'autopush 0 at 32, autopull 0 at 5, in shifts right, out shifts left|    mov y, ~x [3]|    wait 0 gpio 15|    pull ifempty noblock|    push noblock|    out null, 7|    pull noblock|    pull noblock|    mov x, ~osr|    pull block [3]|    in x, 32|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p266():
    mov(isr, invert(null))
    in_(y, 8)[3]
    pull()
    mov(isr, isr)
    out(null, 32)[1]
    in_(isr, 3)[1]
    out(y, 1)[1]
    mov(isr, x)
    out(y, 8)
    mov(isr, null)
    in_(osr, 3)
    pull()
    label("done")
    jmp("done")

CASES.append((266, p266, 1, 2, 13, [2779096485, 512232390, 4294967295], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 2, 'y': 0, 'osr': 512232390}, 'autopush 0 at 8, autopull 0 at 32, in shifts right, out shifts left|    mov isr, ~null|    in y, 8 [3]|    pull block|    mov isr, isr|    out null, 32 [1]|    in isr, 3 [1]|    out y, 1 [1]|    mov isr, x|    out y, 8|    mov isr, null|    in osr, 3|    pull block|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p267():
    jmp(y_dec, "l1")
    label("l1")
    jmp(not_y, "l4")[1]
    mov(x, invert(x))
    pull()
    label("l4")
    jmp(pin, "done")
    jmp(not_x, "done")
    label("done")
    jmp("done")

CASES.append((267, p267, 1, 1, 30, [0, 4294967295], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 4294967294, 'y': 29, 'osr': 0}, 'autopush 1 at 8, autopull 1 at 32, in shifts left, out shifts left|    jmp y-- l1|l1:|    jmp !y l4 [1]|    mov x, ~x|    pull block|l4:|    jmp pin done|    jmp !x done|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p268():
    push()[1]
    mov(y, invert(x))
    push(noblock)
    push()
    in_(osr, 1)
    label("done")
    jmp("done")

CASES.append((268, p268, 0, 28, 27, [3753023642, 2779096485], {'rx': [0, 0, 0], 'tx_left': 2, 'isr': 0, 'x': 28, 'y': 4294967267, 'osr': 0}, 'autopush 1 at 5, autopull 0 at 31, in shifts right, out shifts right|    push block [1]|    mov y, ~x|    push noblock|    push block|    in osr, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p269():
    in_(null, 32)
    mov(y, reverse(isr))
    pull(ifempty)
    out(x, 4)[1]
    set(x, 30)[3]
    mov(y, x)
    mov(isr, invert(x))[1]
    in_(y, 2)[1]
    jmp("l9")[3]
    label("l9")
    pull(noblock)[3]
    pull(ifempty, noblock)
    out(x, 20)
    label("done")
    jmp("done")

CASES.append((269, p269, 1, 23, 1, [4089180579, 0, 3069239741, 455765381], {'rx': [], 'tx_left': 2, 'isr': 3221225464, 'x': 0, 'y': 30, 'osr': 0}, 'autopush 0 at 31, autopull 0 at 5, in shifts right, out shifts left|    in null, 32|    mov y, ::isr|    pull ifempty block|    out x, 4 [1]|    set x, 30 [3]|    mov y, x|    mov isr, ~x [1]|    in y, 2 [1]|    jmp l9 [3]|l9:|    pull noblock [3]|    pull ifempty noblock|    out x, 20|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p270():
    mov(osr, reverse(isr))
    in_(isr, 1)
    jmp(x_dec, "l3")[3]
    label("l3")
    mov(osr, y)[1]
    mov(osr, invert(y))
    wait(1, gpio, 15)
    label("done")
    jmp("done")

CASES.append((270, p270, 1, 14, 21, [2147483649, 2147483649], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 13, 'y': 21, 'osr': 4294967274}, 'autopush 0 at 16, autopull 0 at 32, in shifts left, out shifts right|    mov osr, ::isr|    in isr, 1|    jmp x-- l3 [3]|l3:|    mov osr, y [1]|    mov osr, ~y|    wait 1 gpio 15|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=0)
def p271():
    mov(x, osr)[3]
    in_(x, 31)
    jmp(not_y, "l3")[1]
    label("l3")
    mov(isr, x)
    set(y, 21)[1]
    push(noblock)
    out(x, 16)
    out(isr, 1)
    pull(ifempty, noblock)
    label("done")
    jmp("done")

CASES.append((271, p271, 0, 18, 13, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 21, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 1, in shifts right, out shifts left|    mov x, osr [3]|    in x, 31|    jmp !y l3 [1]|l3:|    mov isr, x|    set y, 21 [1]|    push noblock|    out x, 16|    out isr, 1|    pull ifempty noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=5, in_shiftdir=0, out_shiftdir=0)
def p272():
    pull()
    out(x, 16)
    mov(x, y)
    mov(isr, osr)
    wait(1, pin, 0)[1]
    set(x, 16)
    in_(pins, 1)[3]
    label("done")
    jmp("done")

CASES.append((272, p272, 1, 5, 13, [4294967295, 2341160060, 4294967295], {'rx': [], 'tx_left': 2, 'isr': 4294836225, 'x': 16, 'y': 13, 'osr': 4294901760}, 'autopush 0 at 32, autopull 0 at 5, in shifts left, out shifts left|    pull block|    out x, 16|    mov x, y|    mov isr, osr|    wait 1 pin 0 [1]|    set x, 16|    in pins, 1 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=0)
def p273():
    jmp(not_y, "l1")[3]
    label("l1")
    out(null, 4)
    jmp(x_not_y, "done")[3]
    label("done")
    jmp("done")

CASES.append((273, p273, 1, 18, 30, [2779096485], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 18, 'y': 30, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 1, in shifts left, out shifts left|    jmp !y l1 [3]|l1:|    out null, 4|    jmp x!=y done [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p274():
    pull()
    set(x, 7)
    in_(x, 1)
    mov(osr, reverse(null))[1]
    out(y, 4)[1]
    jmp(y_dec, "done")
    jmp(not_y, "done")[1]
    label("done")
    jmp("done")

CASES.append((274, p274, 1, 2, 0, [4294967295], {'rx': [], 'tx_left': 0, 'isr': 2147483648, 'x': 7, 'y': 4294967295, 'osr': 0}, 'autopush 0 at 8, autopull 0 at 31, in shifts right, out shifts left|    pull block|    set x, 7|    in x, 1|    mov osr, ::null [1]|    out y, 4 [1]|    jmp y-- done|    jmp !y done [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=True, pull_thresh=8, in_shiftdir=1, out_shiftdir=0)
def p275():
    jmp(y_dec, "l5")
    mov(x, isr)[3]
    jmp(x_dec, "l9")[3]
    jmp("l9")
    push()
    label("l5")
    out(y, 1)
    wait(1, pin, 0)[3]
    out(null, 28)[3]
    in_(pins, 1)[3]
    label("l9")
    out(isr, 4)[3]
    label("done")
    jmp("done")

CASES.append((275, p275, 0, 20, 15, [753495221, 0], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 20, 'y': 0, 'osr': 1506990442}, 'autopush 1 at 16, autopull 1 at 8, in shifts right, out shifts left|    jmp y-- l5|    mov x, isr [3]|    jmp x-- l9 [3]|    jmp l9|    push block|l5:|    out y, 1|    wait 1 pin 0 [3]|    out null, 28 [3]|    in pins, 1 [3]|l9:|    out isr, 4 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p276():
    jmp(x_not_y, "l8")
    jmp(x_not_y, "l7")
    jmp(x_dec, "l3")
    label("l3")
    push(iffull, noblock)
    push(noblock)[1]
    in_(pins, 1)[3]
    set(y, 17)[3]
    label("l7")
    push(noblock)
    label("l8")
    in_(pins, 1)[1]
    label("done")
    jmp("done")

CASES.append((276, p276, 0, 23, 15, [1520147130, 4294967295, 2485864328], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 23, 'y': 15, 'osr': 1520147130}, 'autopush 1 at 32, autopull 1 at 32, in shifts right, out shifts right|    jmp x!=y l8|    jmp x!=y l7|    jmp x-- l3|l3:|    push iffull noblock|    push noblock [1]|    in pins, 1 [3]|    set y, 17 [3]|l7:|    push noblock|l8:|    in pins, 1 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p277():
    wait(0, pin, 0)
    jmp(x_not_y, "done")
    pull()
    in_(isr, 16)
    mov(osr, invert(osr))
    mov(osr, reverse(y))[1]
    label("done")
    jmp("done")

CASES.append((277, p277, 0, 21, 5, [1195574414, 4294967295, 2779096485, 2147483649], {'rx': [], 'tx_left': 4, 'isr': 0, 'x': 21, 'y': 5, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 16, in shifts right, out shifts right|    wait 0 pin 0|    jmp x!=y done|    pull block|    in isr, 16|    mov osr, ~osr|    mov osr, ::y [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p278():
    jmp(x_dec, "l2")
    jmp(x_dec, "l2")
    label("l2")
    in_(y, 16)
    label("done")
    jmp("done")

CASES.append((278, p278, 1, 29, 9, [627160181, 2147483649], {'rx': [589824], 'tx_left': 1, 'isr': 0, 'x': 28, 'y': 9, 'osr': 627160181}, 'autopush 1 at 16, autopull 1 at 16, in shifts right, out shifts right|    jmp x-- l2|    jmp x-- l2|l2:|    in y, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p279():
    jmp(x_not_y, "done")
    in_(null, 16)
    mov(osr, x)[1]
    mov(x, y)
    set(x, 18)[1]
    label("done")
    jmp("done")

CASES.append((279, p279, 0, 11, 18, [4294967295, 2779096485, 4294967295, 0], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 11, 'y': 18, 'osr': 4294967295}, 'autopush 0 at 32, autopull 1 at 31, in shifts left, out shifts right|    jmp x!=y done|    in null, 16|    mov osr, x [1]|    mov x, y|    set x, 18 [1]|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_13: %d programs, %d different" % (len(CASES), different))
