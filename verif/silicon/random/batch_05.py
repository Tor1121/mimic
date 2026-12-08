# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_05.py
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


@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p100():
    in_(y, 1)[1]
    jmp(not_y, "done")
    mov(isr, invert(y))
    jmp(x_dec, "done")
    label("done")
    jmp("done")

CASES.append((100, p100, 0, 24, 1, [0, 4294967295], {'rx': [], 'tx_left': 1, 'isr': 4294967294, 'x': 23, 'y': 1, 'osr': 0}, 'autopush 0 at 16, autopull 1 at 31, in shifts right, out shifts left|    in y, 1 [1]|    jmp !y done|    mov isr, ~y|    jmp x-- done|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p101():
    mov(osr, x)[3]
    in_(x, 16)[1]
    mov(isr, invert(x))[3]
    mov(isr, isr)[3]
    out(y, 1)[1]
    jmp(not_y, "done")
    out(x, 8)[1]
    push(noblock)
    pull(noblock)
    label("done")
    jmp("done")

CASES.append((101, p101, 1, 11, 6, [4294967295, 2147483649, 4283372869], {'rx': [4294967284], 'tx_left': 2, 'isr': 0, 'x': 5, 'y': 1, 'osr': 4294967295}, 'autopush 1 at 32, autopull 1 at 32, in shifts right, out shifts right|    mov osr, x [3]|    in x, 16 [1]|    mov isr, ~x [3]|    mov isr, isr [3]|    out y, 1 [1]|    jmp !y done|    out x, 8 [1]|    push noblock|    pull noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p102():
    in_(isr, 8)[1]
    mov(isr, reverse(x))
    mov(osr, null)
    jmp(pin, "l5")
    jmp(not_osre, "l5")
    label("l5")
    pull()[3]
    label("done")
    jmp("done")

CASES.append((102, p102, 0, 9, 15, [4294967295, 1508317967], {'rx': [], 'tx_left': 1, 'isr': 2415919104, 'x': 9, 'y': 15, 'osr': 4294967295}, 'autopush 0 at 16, autopull 0 at 31, in shifts right, out shifts left|    in isr, 8 [1]|    mov isr, ::x|    mov osr, null|    jmp pin l5|    jmp !osre l5|l5:|    pull block [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=0)
def p103():
    mov(y, reverse(null))
    mov(x, isr)[3]
    in_(osr, 8)[3]
    in_(pins, 1)
    label("done")
    jmp("done")

CASES.append((103, p103, 0, 27, 12, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 1 at 5, autopull 0 at 8, in shifts left, out shifts left|    mov y, ::null|    mov x, isr [3]|    in osr, 8 [3]|    in pins, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=0)
def p104():
    pull()[3]
    out(x, 4)
    out(null, 1)
    in_(null, 3)
    out(x, 1)
    wait(0, pin, 0)[1]
    label("done")
    jmp("done")

CASES.append((104, p104, 1, 2, 14, [1264489059, 2337339453, 0], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 0, 'y': 14, 'osr': 3617888448}, 'autopush 1 at 31, autopull 0 at 1, in shifts left, out shifts left|    pull block [3]|    out x, 4|    out null, 1|    in null, 3|    out x, 1|    wait 0 pin 0 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=0)
def p105():
    jmp(pin, "l7")
    jmp(x_not_y, "l8")[3]
    mov(x, reverse(null))
    in_(null, 1)[1]
    set(y, 0)
    in_(x, 1)[1]
    jmp(y_dec, "l7")
    label("l7")
    jmp(pin, "done")[3]
    label("l8")
    mov(x, isr)[1]
    push(iffull)
    out(x, 32)[3]
    label("done")
    jmp("done")

CASES.append((105, p105, 1, 5, 1, [2779096485, 2779096485, 2147483649], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 5, 'y': 1, 'osr': 2779096485}, 'autopush 0 at 5, autopull 1 at 31, in shifts left, out shifts left|    jmp pin l7|    jmp x!=y l8 [3]|    mov x, ::null|    in null, 1 [1]|    set y, 0|    in x, 1 [1]|    jmp y-- l7|l7:|    jmp pin done [3]|l8:|    mov x, isr [1]|    push iffull block|    out x, 32 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=True, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p106():
    pull(noblock)
    jmp(pin, "l3")
    in_(x, 31)
    label("l3")
    out(x, 20)
    push()
    out(y, 32)[3]
    label("done")
    jmp("done")

CASES.append((106, p106, 0, 26, 12, [4294967295, 4294967295, 2779096485], {'rx': [52], 'tx_left': 1, 'isr': 0, 'x': 1048575, 'y': 4293918720, 'osr': 4294967295}, 'autopush 0 at 31, autopull 1 at 31, in shifts right, out shifts left|    pull noblock|    jmp pin l3|    in x, 31|l3:|    out x, 20|    push block|    out y, 32 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p107():
    push(iffull, noblock)
    jmp(not_x, "l8")[3]
    in_(isr, 3)[3]
    set(x, 31)
    mov(y, invert(null))
    out(x, 15)
    mov(isr, isr)
    pull(ifempty, noblock)[1]
    label("l8")
    mov(y, reverse(null))
    label("done")
    jmp("done")

CASES.append((107, p107, 1, 24, 29, [4294967295], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 32767, 'y': 0, 'osr': 4294934528}, 'autopush 0 at 16, autopull 1 at 32, in shifts left, out shifts left|    push iffull noblock|    jmp !x l8 [3]|    in isr, 3 [3]|    set x, 31|    mov y, ~null|    out x, 15|    mov isr, isr|    pull ifempty noblock [1]|l8:|    mov y, ::null|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p108():
    in_(x, 31)[3]
    pull(noblock)
    push(iffull, noblock)
    out(null, 4)[1]
    label("done")
    jmp("done")

CASES.append((108, p108, 1, 22, 25, [4294967295, 4294967295, 1093196036, 4294967295], {'rx': [44], 'tx_left': 2, 'isr': 0, 'x': 22, 'y': 25, 'osr': 4294967295}, 'autopush 0 at 16, autopull 1 at 1, in shifts right, out shifts right|    in x, 31 [3]|    pull noblock|    push iffull noblock|    out null, 4 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p109():
    mov(y, null)[3]
    mov(isr, reverse(isr))
    in_(y, 3)[1]
    out(null, 32)
    mov(x, y)
    mov(osr, reverse(null))
    out(y, 1)
    set(x, 25)[3]
    out(x, 4)
    jmp(not_y, "done")[1]
    label("done")
    jmp("done")

CASES.append((109, p109, 1, 8, 31, [2525404098, 4294967295, 2147483649, 4294967295], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 31, autopull 1 at 32, in shifts left, out shifts left|    mov y, null [3]|    mov isr, ::isr|    in y, 3 [1]|    out null, 32|    mov x, y|    mov osr, ::null|    out y, 1|    set x, 25 [3]|    out x, 4|    jmp !y done [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=0)
def p110():
    push()
    out(isr, 4)
    jmp(y_dec, "l6")
    in_(pins, 1)[1]
    in_(x, 3)
    mov(y, invert(isr))[3]
    label("l6")
    in_(x, 3)[3]
    in_(y, 25)
    pull(ifempty)
    label("done")
    jmp("done")

CASES.append((110, p110, 0, 8, 15, [172687203, 2779096485], {'rx': [0, 14], 'tx_left': 1, 'isr': 0, 'x': 8, 'y': 14, 'osr': 172687203}, 'autopush 1 at 8, autopull 0 at 8, in shifts left, out shifts left|    push block|    out isr, 4|    jmp y-- l6|    in pins, 1 [1]|    in x, 3|    mov y, ~isr [3]|l6:|    in x, 3 [3]|    in y, 25|    pull ifempty block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p111():
    in_(y, 8)[1]
    set(y, 31)
    jmp(not_y, "l4")
    push(noblock)[1]
    label("l4")
    mov(x, isr)
    in_(y, 6)
    set(y, 10)
    jmp(not_y, "l8")[3]
    label("l8")
    mov(x, x)[1]
    label("done")
    jmp("done")

CASES.append((111, p111, 1, 31, 17, [2147483649, 4294967295, 2779096485], {'rx': [285212672], 'tx_left': 2, 'isr': 2080374784, 'x': 0, 'y': 10, 'osr': 2147483649}, 'autopush 0 at 8, autopull 1 at 32, in shifts right, out shifts right|    in y, 8 [1]|    set y, 31|    jmp !y l4|    push noblock [1]|l4:|    mov x, isr|    in y, 6|    set y, 10|    jmp !y l8 [3]|l8:|    mov x, x [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p112():
    in_(y, 1)
    in_(null, 15)
    in_(null, 1)[1]
    in_(pins, 1)
    pull()
    out(y, 16)
    wait(0, pin, 0)
    label("done")
    jmp("done")

CASES.append((112, p112, 1, 8, 15, [2147483649, 0, 4294967295, 2147483649], {'rx': [65536], 'tx_left': 3, 'isr': 2147483648, 'x': 8, 'y': 1, 'osr': 32768}, 'autopush 1 at 16, autopull 0 at 1, in shifts right, out shifts right|    in y, 1|    in null, 15|    in null, 1 [1]|    in pins, 1|    pull block|    out y, 16|    wait 0 pin 0|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=1)
def p113():
    out(isr, 32)
    out(null, 4)[1]
    in_(osr, 32)
    label("done")
    jmp("done")

CASES.append((113, p113, 1, 30, 10, [2779096485], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 30, 'y': 10, 'osr': 0}, 'autopush 0 at 31, autopull 0 at 8, in shifts left, out shifts right|    out isr, 32|    out null, 4 [1]|    in osr, 32|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p114():
    mov(y, osr)[3]
    out(null, 32)[3]
    in_(osr, 3)[1]
    push(noblock)
    label("done")
    jmp("done")

CASES.append((114, p114, 0, 0, 27, [2147483649, 4294967295, 4294967295, 0], {'rx': [0], 'tx_left': 4, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 16, autopull 0 at 31, in shifts right, out shifts right|    mov y, osr [3]|    out null, 32 [3]|    in osr, 3 [1]|    push noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=False, pull_thresh=8, in_shiftdir=1, out_shiftdir=1)
def p115():
    jmp(x_not_y, "done")[3]
    jmp(pin, "l2")
    label("l2")
    out(x, 4)[1]
    label("done")
    jmp("done")

CASES.append((115, p115, 1, 10, 9, [343523835, 0, 2779096485, 2147483649], {'rx': [], 'tx_left': 4, 'isr': 0, 'x': 10, 'y': 9, 'osr': 0}, 'autopush 1 at 16, autopull 0 at 8, in shifts right, out shifts right|    jmp x!=y done [3]|    jmp pin l2|l2:|    out x, 4 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=False, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p116():
    out(x, 8)
    pull()
    mov(x, invert(null))
    jmp(x_dec, "l5")
    in_(x, 16)
    label("l5")
    out(y, 32)
    out(y, 1)
    out(null, 1)
    label("done")
    jmp("done")

CASES.append((116, p116, 0, 21, 6, [4139030010, 3928690355, 2779096485, 2973890841], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 4294967294, 'y': 0, 'osr': 0}, 'autopush 1 at 16, autopull 0 at 16, in shifts left, out shifts left|    out x, 8|    pull block|    mov x, ~null|    jmp x-- l5|    in x, 16|l5:|    out y, 32|    out y, 1|    out null, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=5, in_shiftdir=0, out_shiftdir=1)
def p117():
    jmp(not_x, "l6")[1]
    mov(osr, y)[3]
    push(noblock)
    pull(noblock)[1]
    out(x, 31)[1]
    mov(y, invert(y))[3]
    label("l6")
    push(iffull, noblock)
    label("done")
    jmp("done")

CASES.append((117, p117, 0, 9, 8, [2993100402, 1297027310], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 8, 'y': 4294967287, 'osr': 1297027310}, 'autopush 1 at 32, autopull 1 at 5, in shifts left, out shifts right|    jmp !x l6 [1]|    mov osr, y [3]|    push noblock|    pull noblock [1]|    out x, 31 [1]|    mov y, ~y [3]|l6:|    push iffull noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=8, in_shiftdir=0, out_shiftdir=0)
def p118():
    out(x, 32)
    set(x, 4)[1]
    out(x, 8)[1]
    jmp("l4")
    label("l4")
    mov(x, reverse(y))[3]
    label("done")
    jmp("done")

CASES.append((118, p118, 1, 6, 11, [2147483649], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 4, 'y': 11, 'osr': 0}, 'autopush 0 at 32, autopull 1 at 8, in shifts left, out shifts left|    out x, 32|    set x, 4 [1]|    out x, 8 [1]|    jmp l4|l4:|    mov x, ::y [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=True, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p119():
    in_(isr, 31)
    out(null, 8)[3]
    out(isr, 8)[3]
    in_(pins, 1)
    jmp(pin, "l8")
    out(null, 1)[3]
    in_(x, 16)[3]
    push()
    label("l8")
    pull()
    out(y, 16)
    out(x, 1)[1]
    label("done")
    jmp("done")

CASES.append((119, p119, 0, 8, 24, [1692472544], {'rx': [524288], 'tx_left': 0, 'isr': 0, 'x': 8, 'y': 24, 'osr': 700448768}, 'autopush 0 at 1, autopull 1 at 31, in shifts right, out shifts left|    in isr, 31|    out null, 8 [3]|    out isr, 8 [3]|    in pins, 1|    jmp pin l8|    out null, 1 [3]|    in x, 16 [3]|    push block|l8:|    pull block|    out y, 16|    out x, 1 [1]|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_05: %d programs, %d different" % (len(CASES), different))
