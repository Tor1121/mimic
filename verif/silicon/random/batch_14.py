# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_14.py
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


@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p280():
    push(iffull)[3]
    pull(noblock)
    out(null, 27)
    pull(ifempty, noblock)[3]
    pull(ifempty, noblock)
    jmp(not_osre, "done")[3]
    pull(ifempty, noblock)
    out(isr, 32)
    set(y, 13)[1]
    jmp(pin, "done")
    out(isr, 32)[3]
    label("done")
    jmp("done")

CASES.append((280, p280, 0, 3, 4, [2779096485, 2147483649, 4294967295, 2147483649], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 3, 'y': 4, 'osr': 20}, 'autopush 0 at 5, autopull 0 at 32, in shifts right, out shifts right|    push iffull block [3]|    pull noblock|    out null, 27|    pull ifempty noblock [3]|    pull ifempty noblock|    jmp !osre done [3]|    pull ifempty noblock|    out isr, 32|    set y, 13 [1]|    jmp pin done|    out isr, 32 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=False, pull_thresh=16, in_shiftdir=0, out_shiftdir=1)
def p281():
    mov(y, y)
    out(isr, 16)[3]
    in_(y, 16)[1]
    mov(osr, x)[1]
    pull(ifempty, noblock)
    pull()[1]
    jmp(not_y, "done")[1]
    jmp(not_osre, "done")[1]
    in_(isr, 3)
    label("done")
    jmp("done")

CASES.append((281, p281, 1, 3, 21, [0, 2779096485], {'rx': [21], 'tx_left': 1, 'isr': 0, 'x': 3, 'y': 21, 'osr': 0}, 'autopush 1 at 1, autopull 0 at 16, in shifts left, out shifts right|    mov y, y|    out isr, 16 [3]|    in y, 16 [1]|    mov osr, x [1]|    pull ifempty noblock|    pull block [1]|    jmp !y done [1]|    jmp !osre done [1]|    in isr, 3|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=1)
def p282():
    mov(y, null)
    mov(x, reverse(isr))[1]
    mov(osr, osr)[3]
    jmp(not_y, "l5")
    in_(isr, 23)
    label("l5")
    mov(isr, osr)
    mov(osr, invert(null))[3]
    in_(x, 10)[1]
    out(x, 21)[1]
    label("done")
    jmp("done")

CASES.append((282, p282, 0, 26, 3, [0, 2147483649, 2270994099], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 2097151, 'y': 0, 'osr': 2047}, 'autopush 0 at 32, autopull 0 at 1, in shifts left, out shifts right|    mov y, null|    mov x, ::isr [1]|    mov osr, osr [3]|    jmp !y l5|    in isr, 23|l5:|    mov isr, osr|    mov osr, ~null [3]|    in x, 10 [1]|    out x, 21 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p283():
    out(null, 1)[1]
    jmp(not_x, "l2")[3]
    label("l2")
    push()
    in_(pins, 1)
    set(y, 5)[3]
    label("done")
    jmp("done")

CASES.append((283, p283, 0, 30, 8, [4294967295, 0], {'rx': [0], 'tx_left': 2, 'isr': 0, 'x': 30, 'y': 5, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 16, in shifts left, out shifts left|    out null, 1 [1]|    jmp !x l2 [3]|l2:|    push block|    in pins, 1|    set y, 5 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=1)
def p284():
    in_(osr, 8)[1]
    in_(isr, 31)
    out(isr, 8)
    label("done")
    jmp("done")

CASES.append((284, p284, 0, 15, 23, [2147483649], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 15, 'y': 23, 'osr': 0}, 'autopush 0 at 5, autopull 0 at 1, in shifts left, out shifts right|    in osr, 8 [1]|    in isr, 31|    out isr, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p285():
    mov(x, invert(x))
    in_(isr, 1)
    mov(x, invert(x))[3]
    mov(osr, invert(null))
    set(y, 22)[1]
    in_(isr, 31)[3]
    in_(x, 16)
    wait(0, pin, 0)
    out(null, 4)
    push(iffull, noblock)
    set(x, 16)
    label("done")
    jmp("done")

CASES.append((285, p285, 0, 6, 15, [0], {'rx': [393216], 'tx_left': 0, 'isr': 0, 'x': 16, 'y': 22, 'osr': 4294967280}, 'autopush 0 at 32, autopull 1 at 32, in shifts right, out shifts left|    mov x, ~x|    in isr, 1|    mov x, ~x [3]|    mov osr, ~null|    set y, 22 [1]|    in isr, 31 [3]|    in x, 16|    wait 0 pin 0|    out null, 4|    push iffull noblock|    set x, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=16, in_shiftdir=0, out_shiftdir=1)
def p286():
    push(noblock)[3]
    out(y, 22)
    mov(x, y)
    out(y, 28)[1]
    wait(1, gpio, 15)[1]
    jmp("l9")[1]
    jmp(pin, "l9")
    mov(y, x)[3]
    wait(1, pin, 0)
    label("l9")
    out(y, 16)
    label("done")
    jmp("done")

CASES.append((286, p286, 1, 25, 0, [3062161548, 4294967295, 2147483649, 0], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 319628, 'y': 1, 'osr': 0}, 'autopush 0 at 32, autopull 1 at 16, in shifts left, out shifts right|    push noblock [3]|    out y, 22|    mov x, y|    out y, 28 [1]|    wait 1 gpio 15 [1]|    jmp l9 [1]|    jmp pin l9|    mov y, x [3]|    wait 1 pin 0|l9:|    out y, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p287():
    push(iffull)[3]
    in_(pins, 1)
    out(null, 1)[1]
    mov(x, null)
    out(y, 16)
    jmp(x_not_y, "done")[1]
    jmp(pin, "done")
    jmp(not_y, "done")
    out(y, 16)
    label("done")
    jmp("done")

CASES.append((287, p287, 0, 21, 22, [4294967295], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 8, autopull 0 at 32, in shifts right, out shifts left|    push iffull block [3]|    in pins, 1|    out null, 1 [1]|    mov x, null|    out y, 16|    jmp x!=y done [1]|    jmp pin done|    jmp !y done|    out y, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=0)
def p288():
    mov(isr, null)[1]
    out(y, 1)[3]
    in_(isr, 1)
    out(null, 8)
    in_(pins, 1)
    jmp(pin, "done")
    out(x, 8)
    push()
    mov(isr, x)
    out(x, 30)[1]
    label("done")
    jmp("done")

CASES.append((288, p288, 1, 10, 5, [0, 4294967295, 0], {'rx': [], 'tx_left': 2, 'isr': 1, 'x': 10, 'y': 0, 'osr': 0}, 'autopush 0 at 1, autopull 1 at 31, in shifts left, out shifts left|    mov isr, null [1]|    out y, 1 [3]|    in isr, 1|    out null, 8|    in pins, 1|    jmp pin done|    out x, 8|    push block|    mov isr, x|    out x, 30 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p289():
    out(x, 1)
    in_(y, 1)[1]
    out(y, 4)
    jmp(not_x, "done")
    mov(isr, invert(null))
    jmp(x_dec, "done")[3]
    mov(y, invert(x))[1]
    label("done")
    jmp("done")

CASES.append((289, p289, 0, 0, 13, [], {'rx': [], 'tx_left': 0, 'isr': 2147483648, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 31, autopull 0 at 31, in shifts right, out shifts left|    out x, 1|    in y, 1 [1]|    out y, 4|    jmp !x done|    mov isr, ~null|    jmp x-- done [3]|    mov y, ~x [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=16, in_shiftdir=0, out_shiftdir=1)
def p290():
    in_(null, 16)
    mov(osr, reverse(y))
    mov(x, invert(isr))
    in_(isr, 1)
    mov(x, y)[3]
    jmp(pin, "l10")[3]
    wait(1, pin, 0)
    mov(x, invert(isr))
    jmp("l9")
    label("l9")
    out(x, 16)
    label("l10")
    set(x, 22)[3]
    mov(isr, y)
    label("done")
    jmp("done")

CASES.append((290, p290, 1, 21, 21, [2147483649], {'rx': [], 'tx_left': 1, 'isr': 21, 'x': 22, 'y': 21, 'osr': 2818572288}, 'autopush 1 at 32, autopull 0 at 16, in shifts left, out shifts right|    in null, 16|    mov osr, ::y|    mov x, ~isr|    in isr, 1|    mov x, y [3]|    jmp pin l10 [3]|    wait 1 pin 0|    mov x, ~isr|    jmp l9|l9:|    out x, 16|l10:|    set x, 22 [3]|    mov isr, y|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p291():
    out(isr, 30)
    set(x, 2)[3]
    jmp(y_dec, "done")[3]
    label("done")
    jmp("done")

CASES.append((291, p291, 0, 16, 7, [348107192, 0, 2147483649, 1261368758], {'rx': [], 'tx_left': 4, 'isr': 0, 'x': 2, 'y': 6, 'osr': 0}, 'autopush 0 at 1, autopull 0 at 31, in shifts right, out shifts right|    out isr, 30|    set x, 2 [3]|    jmp y-- done [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=8, in_shiftdir=1, out_shiftdir=1)
def p292():
    push(noblock)
    mov(isr, isr)
    in_(x, 32)
    in_(null, 7)[3]
    out(y, 1)
    push(iffull)
    out(x, 32)
    out(x, 1)
    label("done")
    jmp("done")

CASES.append((292, p292, 1, 18, 23, [2147483649, 0, 4294967295], {'rx': [0, 0], 'tx_left': 1, 'isr': 0, 'x': 0, 'y': 1, 'osr': 0}, 'autopush 0 at 32, autopull 1 at 8, in shifts right, out shifts right|    push noblock|    mov isr, isr|    in x, 32|    in null, 7 [3]|    out y, 1|    push iffull block|    out x, 32|    out x, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p293():
    mov(x, x)[3]
    pull(ifempty)
    mov(y, isr)[1]
    jmp(x_not_y, "l4")
    label("l4")
    pull(ifempty)
    label("done")
    jmp("done")

CASES.append((293, p293, 1, 31, 12, [4294967295, 2147483649, 4294967295, 4294967295], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 31, 'y': 0, 'osr': 4294967295}, 'autopush 0 at 32, autopull 1 at 1, in shifts right, out shifts right|    mov x, x [3]|    pull ifempty block|    mov y, isr [1]|    jmp x!=y l4|l4:|    pull ifempty block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p294():
    mov(y, invert(x))
    jmp(pin, "l4")[3]
    push(noblock)[1]
    wait(1, gpio, 15)
    label("l4")
    pull(noblock)
    mov(x, invert(null))
    mov(y, isr)
    mov(osr, isr)[1]
    mov(osr, isr)
    push(noblock)
    in_(y, 16)
    label("done")
    jmp("done")

CASES.append((294, p294, 0, 19, 19, [2147483649, 2123533158, 2779096485], {'rx': [0], 'tx_left': 3, 'isr': 0, 'x': 19, 'y': 4294967276, 'osr': 0}, 'autopush 0 at 5, autopull 0 at 1, in shifts right, out shifts right|    mov y, ~x|    jmp pin l4 [3]|    push noblock [1]|    wait 1 gpio 15|l4:|    pull noblock|    mov x, ~null|    mov y, isr|    mov osr, isr [1]|    mov osr, isr|    push noblock|    in y, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p295():
    mov(x, invert(osr))
    out(x, 4)[1]
    out(x, 16)
    push(noblock)[1]
    in_(x, 8)
    label("done")
    jmp("done")

CASES.append((295, p295, 0, 26, 6, [1488910447, 2216664064, 2147483649], {'rx': [0], 'tx_left': 3, 'isr': 0, 'x': 0, 'y': 6, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 5, in shifts right, out shifts left|    mov x, ~osr|    out x, 4 [1]|    out x, 16|    push noblock [1]|    in x, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p296():
    out(null, 8)
    pull(noblock)
    in_(null, 13)
    mov(isr, invert(x))
    in_(osr, 16)
    mov(y, invert(null))[3]
    in_(x, 16)[3]
    out(null, 32)
    jmp(not_osre, "done")[3]
    label("done")
    jmp("done")

CASES.append((296, p296, 0, 1, 27, [], {'rx': [0, 131071, 65536], 'tx_left': 0, 'isr': 0, 'x': 1, 'y': 4294967295, 'osr': 0}, 'autopush 1 at 5, autopull 0 at 32, in shifts right, out shifts left|    out null, 8|    pull noblock|    in null, 13|    mov isr, ~x|    in osr, 16|    mov y, ~null [3]|    in x, 16 [3]|    out null, 32|    jmp !osre done [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=0)
def p297():
    out(y, 32)
    pull(ifempty, noblock)
    out(y, 4)[1]
    pull(ifempty)
    jmp(not_x, "done")[1]
    label("done")
    jmp("done")

CASES.append((297, p297, 0, 8, 21, [3605176914, 2848954920], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 8, 'y': 10, 'osr': 2633605760}, 'autopush 0 at 31, autopull 1 at 16, in shifts right, out shifts left|    out y, 32|    pull ifempty noblock|    out y, 4 [1]|    pull ifempty block|    jmp !x done [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p298():
    out(x, 24)
    mov(isr, osr)
    in_(osr, 1)
    out(x, 8)
    in_(y, 32)[1]
    mov(osr, invert(isr))[1]
    set(y, 13)
    wait(1, pin, 0)
    in_(x, 1)[1]
    push()
    out(null, 16)
    in_(y, 32)
    label("done")
    jmp("done")

CASES.append((298, p298, 0, 28, 7, [0], {'rx': [7], 'tx_left': 1, 'isr': 0, 'x': 0, 'y': 13, 'osr': 4294967295}, 'autopush 1 at 32, autopull 0 at 16, in shifts right, out shifts right|    out x, 24|    mov isr, osr|    in osr, 1|    out x, 8|    in y, 32 [1]|    mov osr, ~isr [1]|    set y, 13|    wait 1 pin 0|    in x, 1 [1]|    push block|    out null, 16|    in y, 32|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p299():
    out(x, 4)[3]
    mov(isr, null)[3]
    out(null, 4)
    in_(pins, 1)
    out(isr, 16)
    pull()[1]
    in_(pins, 1)
    out(y, 4)
    label("done")
    jmp("done")

CASES.append((299, p299, 1, 5, 8, [0, 2147483649, 2147483649, 4294967295], {'rx': [], 'tx_left': 3, 'isr': 1, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 1 at 31, autopull 0 at 31, in shifts left, out shifts right|    out x, 4 [3]|    mov isr, null [3]|    out null, 4|    in pins, 1|    out isr, 16|    pull block [1]|    in pins, 1|    out y, 4|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_14: %d programs, %d different" % (len(CASES), different))
