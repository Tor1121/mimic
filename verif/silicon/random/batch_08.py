# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_08.py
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


@rp2.asm_pio(autopush=True, push_thresh=5, autopull=True, pull_thresh=8, in_shiftdir=0, out_shiftdir=0)
def p160():
    in_(x, 8)[1]
    set(x, 24)[1]
    jmp(x_not_y, "l8")
    in_(y, 8)[1]
    pull(ifempty, noblock)
    pull(noblock)
    out(x, 1)
    jmp(not_x, "done")
    label("l8")
    out(null, 32)
    label("done")
    jmp("done")

CASES.append((160, p160, 1, 12, 7, [2779096485, 0, 4294967295], {'rx': [12], 'tx_left': 1, 'isr': 0, 'x': 24, 'y': 7, 'osr': 0}, 'autopush 1 at 5, autopull 1 at 8, in shifts left, out shifts left|    in x, 8 [1]|    set x, 24 [1]|    jmp x!=y l8|    in y, 8 [1]|    pull ifempty noblock|    pull noblock|    out x, 1|    jmp !x done|l8:|    out null, 32|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p161():
    jmp(not_y, "done")
    out(x, 16)
    push(noblock)[3]
    mov(y, x)[3]
    out(null, 4)
    jmp(y_dec, "done")
    pull(ifempty)
    mov(x, invert(x))[1]
    label("done")
    jmp("done")

CASES.append((161, p161, 1, 18, 17, [684542569], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 4294967295, 'y': 4294967295, 'osr': 684542569}, 'autopush 0 at 5, autopull 0 at 32, in shifts left, out shifts left|    jmp !y done|    out x, 16|    push noblock [3]|    mov y, x [3]|    out null, 4|    jmp y-- done|    pull ifempty block|    mov x, ~x [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=0)
def p162():
    mov(y, osr)[3]
    wait(1, pin, 0)[1]
    out(y, 4)[3]
    set(y, 15)
    label("done")
    jmp("done")

CASES.append((162, p162, 0, 19, 0, [3022108942], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 19, 'y': 0, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 1, in shifts left, out shifts left|    mov y, osr [3]|    wait 1 pin 0 [1]|    out y, 4 [3]|    set y, 15|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=1)
def p163():
    mov(x, osr)
    jmp(pin, "l4")
    wait(0, gpio, 15)[3]
    set(y, 29)[3]
    label("l4")
    push(iffull, noblock)[3]
    label("done")
    jmp("done")

CASES.append((163, p163, 1, 11, 2, [4294967295], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 0, 'y': 2, 'osr': 0}, 'autopush 0 at 1, autopull 0 at 5, in shifts right, out shifts right|    mov x, osr|    jmp pin l4|    wait 0 gpio 15 [3]|    set y, 29 [3]|l4:|    push iffull noblock [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p164():
    push()
    pull()[3]
    out(y, 4)
    out(y, 16)
    mov(y, x)
    jmp(not_osre, "l6")
    label("l6")
    push(noblock)
    mov(isr, y)
    label("done")
    jmp("done")

CASES.append((164, p164, 0, 4, 13, [2779096485], {'rx': [0, 0], 'tx_left': 0, 'isr': 4, 'x': 4, 'y': 4, 'osr': 2650}, 'autopush 0 at 31, autopull 0 at 31, in shifts left, out shifts right|    push block|    pull block [3]|    out y, 4|    out y, 16|    mov y, x|    jmp !osre l6|l6:|    push noblock|    mov isr, y|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p165():
    push()
    pull(noblock)[3]
    jmp(y_dec, "done")
    mov(x, reverse(isr))
    mov(osr, null)
    label("done")
    jmp("done")

CASES.append((165, p165, 0, 13, 14, [2779096485, 0, 0, 1733811141], {'rx': [0], 'tx_left': 3, 'isr': 0, 'x': 13, 'y': 13, 'osr': 2779096485}, 'autopush 0 at 5, autopull 0 at 31, in shifts right, out shifts right|    push block|    pull noblock [3]|    jmp y-- done|    mov x, ::isr|    mov osr, null|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p166():
    push()
    in_(null, 1)[1]
    jmp(pin, "l3")
    label("l3")
    mov(y, isr)[3]
    out(x, 4)[1]
    push(noblock)
    jmp(not_y, "l8")
    jmp(y_dec, "l10")
    label("l8")
    out(isr, 23)
    jmp(not_y, "l12")
    label("l10")
    mov(isr, null)[3]
    pull()
    label("l12")
    in_(isr, 16)
    label("done")
    jmp("done")

CASES.append((166, p166, 1, 4, 18, [2147483649, 4294967295, 2147483649], {'rx': [0, 0], 'tx_left': 3, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 16, autopull 0 at 32, in shifts left, out shifts right|    push block|    in null, 1 [1]|    jmp pin l3|l3:|    mov y, isr [3]|    out x, 4 [1]|    push noblock|    jmp !y l8|    jmp y-- l10|l8:|    out isr, 23|    jmp !y l12|l10:|    mov isr, null [3]|    pull block|l12:|    in isr, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p167():
    mov(osr, null)
    in_(isr, 31)[3]
    out(x, 16)[3]
    set(y, 0)
    out(x, 16)[1]
    pull()[1]
    pull()[1]
    jmp(not_x, "l9")
    jmp(not_y, "l10")
    label("l9")
    wait(1, pin, 0)
    label("l10")
    out(y, 8)[3]
    label("done")
    jmp("done")

CASES.append((167, p167, 0, 20, 14, [0], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 31, autopull 1 at 32, in shifts right, out shifts right|    mov osr, null|    in isr, 31 [3]|    out x, 16 [3]|    set y, 0|    out x, 16 [1]|    pull block [1]|    pull block [1]|    jmp !x l9|    jmp !y l10|l9:|    wait 1 pin 0|l10:|    out y, 8 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=1, in_shiftdir=1, out_shiftdir=0)
def p168():
    in_(null, 8)[3]
    push(noblock)
    set(x, 1)
    in_(y, 32)
    label("done")
    jmp("done")

CASES.append((168, p168, 1, 29, 28, [1987677714], {'rx': [0], 'tx_left': 0, 'isr': 28, 'x': 1, 'y': 28, 'osr': 1987677714}, 'autopush 0 at 32, autopull 1 at 1, in shifts right, out shifts left|    in null, 8 [3]|    push noblock|    set x, 1|    in y, 32|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=1, in_shiftdir=0, out_shiftdir=0)
def p169():
    in_(isr, 31)[1]
    pull()
    in_(null, 3)
    mov(y, x)
    push(noblock)
    out(null, 8)
    mov(y, invert(y))
    push(iffull, noblock)
    mov(isr, isr)[3]
    in_(y, 31)
    label("done")
    jmp("done")

CASES.append((169, p169, 1, 2, 1, [4294967295], {'rx': [0], 'tx_left': 0, 'isr': 2147483645, 'x': 2, 'y': 4294967293, 'osr': 4294967040}, 'autopush 0 at 16, autopull 1 at 1, in shifts left, out shifts left|    in isr, 31 [1]|    pull block|    in null, 3|    mov y, x|    push noblock|    out null, 8|    mov y, ~y|    push iffull noblock|    mov isr, isr [3]|    in y, 31|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p170():
    mov(osr, reverse(osr))
    out(isr, 8)[1]
    jmp(x_dec, "done")
    label("done")
    jmp("done")

CASES.append((170, p170, 1, 0, 14, [260136993, 4294967295], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 4294967295, 'y': 14, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 16, in shifts left, out shifts left|    mov osr, ::osr|    out isr, 8 [1]|    jmp x-- done|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=False, pull_thresh=8, in_shiftdir=1, out_shiftdir=1)
def p171():
    out(isr, 8)
    out(isr, 28)[3]
    in_(y, 3)
    pull(noblock)[3]
    out(y, 8)
    pull()
    label("done")
    jmp("done")

CASES.append((171, p171, 0, 15, 22, [], {'rx': [3221225472], 'tx_left': 0, 'isr': 0, 'x': 15, 'y': 15, 'osr': 0}, 'autopush 1 at 5, autopull 0 at 8, in shifts right, out shifts right|    out isr, 8|    out isr, 28 [3]|    in y, 3|    pull noblock [3]|    out y, 8|    pull block|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=16, in_shiftdir=1, out_shiftdir=0)
def p172():
    push(iffull, noblock)
    out(isr, 8)
    mov(isr, reverse(null))[3]
    set(y, 12)[1]
    pull(ifempty, noblock)
    jmp(not_osre, "done")[1]
    label("done")
    jmp("done")

CASES.append((172, p172, 0, 14, 10, [2147483649, 2779096485], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 14, 'y': 12, 'osr': 2147483649}, 'autopush 1 at 32, autopull 0 at 16, in shifts right, out shifts left|    push iffull noblock|    out isr, 8|    mov isr, ::null [3]|    set y, 12 [1]|    pull ifempty noblock|    jmp !osre done [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=1, in_shiftdir=0, out_shiftdir=1)
def p173():
    jmp(not_x, "l3")[3]
    out(isr, 4)
    out(x, 16)
    label("l3")
    in_(isr, 1)[3]
    in_(x, 32)
    push(iffull, noblock)
    mov(y, invert(isr))
    set(x, 1)[3]
    label("done")
    jmp("done")

CASES.append((173, p173, 0, 16, 11, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 16, 'y': 11, 'osr': 0}, 'autopush 0 at 8, autopull 1 at 1, in shifts left, out shifts right|    jmp !x l3 [3]|    out isr, 4|    out x, 16|l3:|    in isr, 1 [3]|    in x, 32|    push iffull noblock|    mov y, ~isr|    set x, 1 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p174():
    wait(0, pin, 0)
    pull()[3]
    wait(0, gpio, 15)
    label("done")
    jmp("done")

CASES.append((174, p174, 0, 9, 31, [4294967295], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 9, 'y': 31, 'osr': 4294967295}, 'autopush 1 at 32, autopull 1 at 32, in shifts left, out shifts left|    wait 0 pin 0|    pull block [3]|    wait 0 gpio 15|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p175():
    pull(noblock)[1]
    out(null, 16)[1]
    jmp(x_not_y, "l4")
    mov(osr, y)
    label("l4")
    pull(ifempty, noblock)
    mov(y, osr)[3]
    mov(osr, invert(osr))
    label("done")
    jmp("done")

CASES.append((175, p175, 1, 24, 16, [2147483649, 4096835681], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 24, 'y': 32768, 'osr': 4294934527}, 'autopush 0 at 31, autopull 0 at 32, in shifts right, out shifts right|    pull noblock [1]|    out null, 16 [1]|    jmp x!=y l4|    mov osr, y|l4:|    pull ifempty noblock|    mov y, osr [3]|    mov osr, ~osr|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p176():
    out(null, 32)[3]
    jmp(not_y, "l5")
    in_(isr, 3)
    in_(isr, 3)
    push(iffull)[1]
    label("l5")
    in_(null, 8)
    label("done")
    jmp("done")

CASES.append((176, p176, 0, 1, 29, [4294967295, 2147483649], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 1, 'y': 29, 'osr': 2147483649}, 'autopush 0 at 5, autopull 1 at 16, in shifts right, out shifts right|    out null, 32 [3]|    jmp !y l5|    in isr, 3|    in isr, 3|    push iffull block [1]|l5:|    in null, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p177():
    jmp("l4")
    in_(osr, 32)[1]
    mov(osr, reverse(osr))
    jmp(x_not_y, "l4")[1]
    label("l4")
    push()
    label("done")
    jmp("done")

CASES.append((177, p177, 0, 11, 11, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 11, 'y': 11, 'osr': 0}, 'autopush 0 at 8, autopull 0 at 32, in shifts right, out shifts left|    jmp l4|    in osr, 32 [1]|    mov osr, ::osr|    jmp x!=y l4 [1]|l4:|    push block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=True, pull_thresh=5, in_shiftdir=0, out_shiftdir=1)
def p178():
    in_(x, 8)[3]
    out(isr, 32)[1]
    in_(pins, 1)
    in_(null, 1)[3]
    in_(null, 3)[3]
    mov(y, isr)
    out(isr, 16)
    out(x, 1)
    jmp(x_dec, "l11")
    out(y, 8)[3]
    in_(x, 16)
    label("l11")
    in_(y, 8)[1]
    label("done")
    jmp("done")

CASES.append((178, p178, 0, 18, 11, [], {'rx': [], 'tx_left': 0, 'isr': 18, 'x': 18, 'y': 11, 'osr': 0}, 'autopush 0 at 31, autopull 1 at 5, in shifts left, out shifts right|    in x, 8 [3]|    out isr, 32 [1]|    in pins, 1|    in null, 1 [3]|    in null, 3 [3]|    mov y, isr|    out isr, 16|    out x, 1|    jmp x-- l11|    out y, 8 [3]|    in x, 16|l11:|    in y, 8 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=True, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p179():
    jmp(y_dec, "l1")
    label("l1")
    jmp(x_not_y, "l4")
    in_(x, 10)
    out(y, 16)[3]
    label("l4")
    in_(isr, 3)[3]
    wait(0, gpio, 15)[1]
    out(y, 32)[3]
    jmp(not_x, "done")
    out(isr, 8)
    out(isr, 32)[3]
    label("done")
    jmp("done")

CASES.append((179, p179, 1, 2, 2, [0, 0, 4294967295], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 2, 'y': 1, 'osr': 0}, 'autopush 1 at 5, autopull 1 at 5, in shifts right, out shifts left|    jmp y-- l1|l1:|    jmp x!=y l4|    in x, 10|    out y, 16 [3]|l4:|    in isr, 3 [3]|    wait 0 gpio 15 [1]|    out y, 32 [3]|    jmp !x done|    out isr, 8|    out isr, 32 [3]|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_08: %d programs, %d different" % (len(CASES), different))
