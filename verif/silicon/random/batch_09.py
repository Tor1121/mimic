# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_09.py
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


@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=1)
def p180():
    mov(osr, isr)
    mov(x, null)
    in_(osr, 32)[1]
    push(noblock)
    in_(null, 2)[1]
    mov(osr, invert(x))
    jmp(not_y, "done")
    in_(x, 31)
    set(y, 24)[3]
    jmp(x_dec, "done")[1]
    label("done")
    jmp("done")

CASES.append((180, p180, 1, 12, 25, [4165227723, 0, 4240019243, 4294967295], {'rx': [0], 'tx_left': 4, 'isr': 0, 'x': 4294967295, 'y': 24, 'osr': 4294967295}, 'autopush 0 at 8, autopull 0 at 5, in shifts right, out shifts right|    mov osr, isr|    mov x, null|    in osr, 32 [1]|    push noblock|    in null, 2 [1]|    mov osr, ~x|    jmp !y done|    in x, 31|    set y, 24 [3]|    jmp x-- done [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p181():
    mov(y, reverse(x))
    jmp(x_dec, "l4")[1]
    set(y, 6)
    out(isr, 19)
    label("l4")
    out(x, 8)[1]
    out(x, 32)
    jmp("l8")[1]
    in_(osr, 16)
    label("l8")
    mov(osr, invert(y))[1]
    wait(0, pin, 0)[1]
    mov(x, reverse(osr))[1]
    in_(osr, 1)
    in_(pins, 1)[3]
    label("done")
    jmp("done")

CASES.append((181, p181, 1, 4, 0, [1859143633], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 0, 'y': 536870912, 'osr': 3758096383}, 'autopush 1 at 5, autopull 0 at 1, in shifts right, out shifts right|    mov y, ::x|    jmp x-- l4 [1]|    set y, 6|    out isr, 19|l4:|    out x, 8 [1]|    out x, 32|    jmp l8 [1]|    in osr, 16|l8:|    mov osr, ~y [1]|    wait 0 pin 0 [1]|    mov x, ::osr [1]|    in osr, 1|    in pins, 1 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p182():
    mov(y, reverse(y))
    push(iffull, noblock)
    in_(isr, 16)
    out(y, 1)[3]
    out(isr, 8)
    in_(isr, 3)[1]
    in_(y, 1)
    mov(osr, reverse(osr))[3]
    mov(x, y)
    push(noblock)
    in_(osr, 16)
    label("done")
    jmp("done")

CASES.append((182, p182, 0, 11, 8, [4294967295], {'rx': [0], 'tx_left': 1, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 16, in shifts left, out shifts left|    mov y, ::y|    push iffull noblock|    in isr, 16|    out y, 1 [3]|    out isr, 8|    in isr, 3 [1]|    in y, 1|    mov osr, ::osr [3]|    mov x, y|    push noblock|    in osr, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=8, in_shiftdir=0, out_shiftdir=1)
def p183():
    jmp(x_dec, "l2")
    wait(0, gpio, 15)
    label("l2")
    in_(isr, 32)
    set(x, 27)
    jmp("l5")
    label("l5")
    in_(isr, 29)
    mov(x, y)
    mov(osr, reverse(x))
    label("done")
    jmp("done")

CASES.append((183, p183, 0, 6, 21, [2147483649, 3109407360, 4294967295, 4294967295], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 21, 'y': 21, 'osr': 2818572288}, 'autopush 0 at 32, autopull 1 at 8, in shifts left, out shifts right|    jmp x-- l2|    wait 0 gpio 15|l2:|    in isr, 32|    set x, 27|    jmp l5|l5:|    in isr, 29|    mov x, y|    mov osr, ::x|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=0)
def p184():
    push(iffull, noblock)
    push(noblock)
    wait(1, pin, 0)
    label("done")
    jmp("done")

CASES.append((184, p184, 1, 11, 16, [2779096485, 2779096485, 499801782], {'rx': [0], 'tx_left': 3, 'isr': 0, 'x': 11, 'y': 16, 'osr': 0}, 'autopush 0 at 1, autopull 0 at 1, in shifts right, out shifts left|    push iffull noblock|    push noblock|    wait 1 pin 0|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p185():
    in_(osr, 32)
    pull()
    set(y, 0)
    out(isr, 8)
    set(x, 7)
    push(noblock)
    in_(pins, 1)
    set(y, 26)[3]
    in_(null, 32)[3]
    set(y, 29)[3]
    set(x, 22)[3]
    mov(x, invert(isr))
    label("done")
    jmp("done")

CASES.append((185, p185, 1, 29, 9, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 29, 'y': 9, 'osr': 0}, 'autopush 1 at 16, autopull 0 at 31, in shifts right, out shifts left|    in osr, 32|    pull block|    set y, 0|    out isr, 8|    set x, 7|    push noblock|    in pins, 1|    set y, 26 [3]|    in null, 32 [3]|    set y, 29 [3]|    set x, 22 [3]|    mov x, ~isr|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p186():
    push(iffull)
    jmp(not_x, "l2")[3]
    label("l2")
    pull(ifempty, noblock)
    out(isr, 32)
    pull(noblock)
    jmp("done")
    label("done")
    jmp("done")

CASES.append((186, p186, 1, 20, 11, [1367423757, 4294967295, 2779096485, 4097412675], {'rx': [], 'tx_left': 2, 'isr': 1367423757, 'x': 20, 'y': 11, 'osr': 4294967295}, 'autopush 0 at 32, autopull 0 at 5, in shifts right, out shifts left|    push iffull block|    jmp !x l2 [3]|l2:|    pull ifempty noblock|    out isr, 32|    pull noblock|    jmp done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p187():
    mov(x, y)
    set(y, 16)
    jmp(x_dec, "l9")[1]
    out(x, 1)
    in_(x, 16)[1]
    pull()
    mov(isr, reverse(null))[1]
    jmp(x_not_y, "l8")
    label("l8")
    set(y, 11)
    label("l9")
    mov(y, isr)[3]
    mov(y, reverse(y))[3]
    mov(osr, y)
    label("done")
    jmp("done")

CASES.append((187, p187, 1, 16, 29, [4294967295, 0], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 28, 'y': 0, 'osr': 0}, 'autopush 0 at 16, autopull 1 at 32, in shifts right, out shifts right|    mov x, y|    set y, 16|    jmp x-- l9 [1]|    out x, 1|    in x, 16 [1]|    pull block|    mov isr, ::null [1]|    jmp x!=y l8|l8:|    set y, 11|l9:|    mov y, isr [3]|    mov y, ::y [3]|    mov osr, y|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=1, in_shiftdir=1, out_shiftdir=0)
def p188():
    mov(osr, null)[1]
    out(x, 4)
    jmp("done")[1]
    label("done")
    jmp("done")

CASES.append((188, p188, 0, 22, 15, [1135298831, 2217177625, 2147483649], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 0, 'y': 15, 'osr': 1135298831}, 'autopush 1 at 32, autopull 1 at 1, in shifts right, out shifts left|    mov osr, null [1]|    out x, 4|    jmp done [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p189():
    out(isr, 16)
    in_(pins, 1)
    pull(noblock)[1]
    in_(y, 32)[1]
    mov(isr, reverse(y))
    in_(null, 3)
    out(x, 16)
    label("done")
    jmp("done")

CASES.append((189, p189, 1, 26, 20, [286212370], {'rx': [20], 'tx_left': 0, 'isr': 1073741824, 'x': 4367, 'y': 20, 'osr': 1091698688}, 'autopush 1 at 32, autopull 0 at 32, in shifts left, out shifts left|    out isr, 16|    in pins, 1|    pull noblock [1]|    in y, 32 [1]|    mov isr, ::y|    in null, 3|    out x, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p190():
    mov(isr, reverse(isr))[3]
    push(noblock)[3]
    set(y, 2)[3]
    mov(y, invert(x))[1]
    pull()[1]
    in_(isr, 13)
    set(y, 16)
    mov(x, invert(y))
    label("done")
    jmp("done")

CASES.append((190, p190, 0, 30, 5, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 30, 'y': 4294967265, 'osr': 0}, 'autopush 0 at 32, autopull 1 at 31, in shifts left, out shifts right|    mov isr, ::isr [3]|    push noblock [3]|    set y, 2 [3]|    mov y, ~x [1]|    pull block [1]|    in isr, 13|    set y, 16|    mov x, ~y|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p191():
    push()
    jmp("l2")
    label("l2")
    jmp(y_dec, "l5")[3]
    mov(osr, reverse(null))
    mov(osr, null)[1]
    label("l5")
    out(isr, 16)
    jmp(y_dec, "done")
    in_(null, 8)
    label("done")
    jmp("done")

CASES.append((191, p191, 1, 18, 25, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 18, 'y': 24, 'osr': 0}, 'autopush 0 at 8, autopull 1 at 32, in shifts right, out shifts right|    push block|    jmp l2|l2:|    jmp y-- l5 [3]|    mov osr, ::null|    mov osr, null [1]|l5:|    out isr, 16|    jmp y-- done|    in null, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p192():
    jmp(pin, "done")
    mov(y, reverse(null))
    set(y, 2)
    jmp(pin, "done")
    wait(0, gpio, 15)
    set(y, 20)[3]
    pull(noblock)
    set(y, 28)[1]
    jmp(pin, "l11")
    in_(x, 8)
    push(noblock)
    label("l11")
    jmp(y_dec, "l12")[1]
    label("l12")
    wait(1, gpio, 15)[3]
    label("done")
    jmp("done")

CASES.append((192, p192, 0, 31, 15, [2779096485], {'rx': [31], 'tx_left': 0, 'isr': 0, 'x': 31, 'y': 27, 'osr': 2779096485}, 'autopush 0 at 16, autopull 1 at 32, in shifts left, out shifts left|    jmp pin done|    mov y, ::null|    set y, 2|    jmp pin done|    wait 0 gpio 15|    set y, 20 [3]|    pull noblock|    set y, 28 [1]|    jmp pin l11|    in x, 8|    push noblock|l11:|    jmp y-- l12 [1]|l12:|    wait 1 gpio 15 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p193():
    in_(osr, 31)
    in_(osr, 31)[3]
    out(x, 4)
    out(isr, 32)
    in_(osr, 12)[3]
    in_(y, 5)
    mov(y, osr)
    in_(x, 16)[1]
    mov(y, y)[1]
    out(null, 1)
    label("done")
    jmp("done")

CASES.append((193, p193, 0, 12, 5, [4294967295, 3467851475, 4294967295, 2147483649], {'rx': [0, 0, 0], 'tx_left': 4, 'isr': 10240, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 1 at 31, autopull 0 at 31, in shifts right, out shifts right|    in osr, 31|    in osr, 31 [3]|    out x, 4|    out isr, 32|    in osr, 12 [3]|    in y, 5|    mov y, osr|    in x, 16 [1]|    mov y, y [1]|    out null, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p194():
    out(y, 8)[1]
    out(x, 8)
    out(isr, 6)
    mov(osr, invert(x))
    mov(y, invert(isr))
    set(x, 30)
    jmp(x_dec, "done")
    out(x, 1)
    out(null, 32)[3]
    label("done")
    jmp("done")

CASES.append((194, p194, 0, 29, 2, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 29, 'y': 2, 'osr': 0}, 'autopush 1 at 8, autopull 1 at 32, in shifts right, out shifts right|    out y, 8 [1]|    out x, 8|    out isr, 6|    mov osr, ~x|    mov y, ~isr|    set x, 30|    jmp x-- done|    out x, 1|    out null, 32 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p195():
    mov(osr, isr)[3]
    mov(x, invert(isr))[1]
    mov(y, invert(isr))
    mov(osr, reverse(osr))[3]
    mov(osr, reverse(isr))
    jmp("l7")
    jmp(x_not_y, "l8")
    label("l7")
    push(noblock)[3]
    label("l8")
    pull(noblock)
    mov(isr, y)[3]
    out(y, 8)
    label("done")
    jmp("done")

CASES.append((195, p195, 0, 6, 27, [], {'rx': [0], 'tx_left': 0, 'isr': 4294967295, 'x': 4294967295, 'y': 255, 'osr': 4294967040}, 'autopush 0 at 31, autopull 0 at 32, in shifts left, out shifts left|    mov osr, isr [3]|    mov x, ~isr [1]|    mov y, ~isr|    mov osr, ::osr [3]|    mov osr, ::isr|    jmp l7|    jmp x!=y l8|l7:|    push noblock [3]|l8:|    pull noblock|    mov isr, y [3]|    out y, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=True, pull_thresh=16, in_shiftdir=0, out_shiftdir=1)
def p196():
    push()[1]
    jmp(x_dec, "l9")[1]
    pull(noblock)[1]
    jmp(x_not_y, "l10")
    mov(osr, isr)[1]
    in_(isr, 16)
    mov(osr, reverse(y))[3]
    push(iffull)
    set(x, 3)
    label("l9")
    in_(y, 8)[1]
    label("l10")
    pull(noblock)
    label("done")
    jmp("done")

CASES.append((196, p196, 1, 15, 8, [], {'rx': [0, 8], 'tx_left': 0, 'isr': 0, 'x': 14, 'y': 8, 'osr': 14}, 'autopush 1 at 8, autopull 1 at 16, in shifts left, out shifts right|    push block [1]|    jmp x-- l9 [1]|    pull noblock [1]|    jmp x!=y l10|    mov osr, isr [1]|    in isr, 16|    mov osr, ::y [3]|    push iffull block|    set x, 3|l9:|    in y, 8 [1]|l10:|    pull noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=True, pull_thresh=8, in_shiftdir=0, out_shiftdir=1)
def p197():
    set(x, 2)
    out(x, 32)
    push(iffull, noblock)
    pull()
    mov(isr, y)
    set(y, 30)
    pull(ifempty)
    label("done")
    jmp("done")

CASES.append((197, p197, 0, 3, 28, [2779096485, 0], {'rx': [], 'tx_left': 0, 'isr': 28, 'x': 2779096485, 'y': 30, 'osr': 0}, 'autopush 1 at 16, autopull 1 at 8, in shifts left, out shifts right|    set x, 2|    out x, 32|    push iffull noblock|    pull block|    mov isr, y|    set y, 30|    pull ifempty block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p198():
    in_(y, 16)[1]
    pull(ifempty, noblock)[3]
    mov(osr, null)[3]
    out(x, 4)
    label("done")
    jmp("done")

CASES.append((198, p198, 0, 11, 29, [4294967295, 2590372117, 1671886616, 2147483649], {'rx': [], 'tx_left': 3, 'isr': 1900544, 'x': 0, 'y': 29, 'osr': 0}, 'autopush 0 at 8, autopull 0 at 1, in shifts right, out shifts right|    in y, 16 [1]|    pull ifempty noblock [3]|    mov osr, null [3]|    out x, 4|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p199():
    jmp("l2")
    jmp(not_y, "l3")[3]
    label("l2")
    out(y, 29)
    label("l3")
    mov(osr, invert(osr))[3]
    in_(pins, 1)
    label("done")
    jmp("done")

CASES.append((199, p199, 0, 15, 13, [4294967295, 4021530939], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 15, 'y': 0, 'osr': 4294967295}, 'autopush 0 at 8, autopull 0 at 32, in shifts left, out shifts right|    jmp l2|    jmp !y l3 [3]|l2:|    out y, 29|l3:|    mov osr, ~osr [3]|    in pins, 1|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_09: %d programs, %d different" % (len(CASES), different))
