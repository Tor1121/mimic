# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_12.py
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


@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=0)
def p240():
    mov(x, reverse(osr))[1]
    pull(noblock)[1]
    out(null, 8)
    label("done")
    jmp("done")

CASES.append((240, p240, 1, 28, 18, [4294967295, 865403559, 4294967295, 3679221095], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 0, 'y': 18, 'osr': 4294967040}, 'autopush 0 at 8, autopull 0 at 8, in shifts left, out shifts left|    mov x, ::osr [1]|    pull noblock [1]|    out null, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p241():
    mov(isr, invert(y))
    mov(y, invert(y))
    jmp(pin, "done")[3]
    push()
    in_(x, 32)[1]
    mov(x, invert(null))
    jmp(x_dec, "l8")
    in_(y, 31)[3]
    label("l8")
    out(isr, 8)[3]
    jmp("done")
    mov(osr, invert(y))
    label("done")
    jmp("done")

CASES.append((241, p241, 0, 14, 25, [0, 2147483649, 2147483649], {'rx': [4294967270], 'tx_left': 2, 'isr': 0, 'x': 4294967294, 'y': 4294967270, 'osr': 0}, 'autopush 0 at 32, autopull 1 at 16, in shifts left, out shifts left|    mov isr, ~y|    mov y, ~y|    jmp pin done [3]|    push block|    in x, 32 [1]|    mov x, ~null|    jmp x-- l8|    in y, 31 [3]|l8:|    out isr, 8 [3]|    jmp done|    mov osr, ~y|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=1, in_shiftdir=0, out_shiftdir=1)
def p242():
    set(y, 1)[1]
    mov(osr, reverse(y))[1]
    push()
    out(x, 16)
    label("done")
    jmp("done")

CASES.append((242, p242, 0, 2, 15, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 1, 'osr': 32768}, 'autopush 0 at 16, autopull 1 at 1, in shifts left, out shifts right|    set y, 1 [1]|    mov osr, ::y [1]|    push block|    out x, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p243():
    wait(1, gpio, 15)[3]
    mov(x, null)
    jmp(x_not_y, "done")
    in_(x, 32)
    set(y, 19)
    label("done")
    jmp("done")

CASES.append((243, p243, 0, 30, 30, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 30, 'y': 30, 'osr': 0}, 'autopush 1 at 8, autopull 0 at 31, in shifts right, out shifts right|    wait 1 gpio 15 [3]|    mov x, null|    jmp x!=y done|    in x, 32|    set y, 19|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p244():
    push()
    out(isr, 4)
    mov(x, x)[1]
    set(x, 15)
    mov(isr, null)[3]
    mov(y, y)
    label("done")
    jmp("done")

CASES.append((244, p244, 1, 31, 18, [4294967295, 0, 4294967295], {'rx': [0], 'tx_left': 2, 'isr': 0, 'x': 15, 'y': 18, 'osr': 268435455}, 'autopush 1 at 5, autopull 1 at 32, in shifts right, out shifts right|    push block|    out isr, 4|    mov x, x [1]|    set x, 15|    mov isr, null [3]|    mov y, y|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=5, in_shiftdir=0, out_shiftdir=0)
def p245():
    set(y, 28)[1]
    set(y, 6)
    in_(y, 16)[1]
    label("done")
    jmp("done")

CASES.append((245, p245, 0, 0, 22, [2147483649, 1870943094], {'rx': [], 'tx_left': 2, 'isr': 6, 'x': 0, 'y': 6, 'osr': 0}, 'autopush 0 at 8, autopull 0 at 5, in shifts left, out shifts left|    set y, 28 [1]|    set y, 6|    in y, 16 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=5, in_shiftdir=0, out_shiftdir=1)
def p246():
    jmp(y_dec, "l1")[3]
    label("l1")
    mov(x, isr)
    in_(pins, 1)
    set(x, 20)
    out(isr, 4)
    mov(osr, y)
    pull()[1]
    jmp("l8")
    label("l8")
    in_(pins, 1)
    label("done")
    jmp("done")

CASES.append((246, p246, 0, 16, 5, [2779096485, 2147483649, 3231016225, 2147483649], {'rx': [], 'tx_left': 3, 'isr': 10, 'x': 20, 'y': 4, 'osr': 4}, 'autopush 1 at 32, autopull 1 at 5, in shifts left, out shifts right|    jmp y-- l1 [3]|l1:|    mov x, isr|    in pins, 1|    set x, 20|    out isr, 4|    mov osr, y|    pull block [1]|    jmp l8|l8:|    in pins, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p247():
    in_(isr, 32)
    push(noblock)[3]
    jmp(x_not_y, "l5")[1]
    jmp("l4")
    label("l4")
    jmp(pin, "done")
    label("l5")
    mov(x, y)[3]
    label("done")
    jmp("done")

CASES.append((247, p247, 0, 27, 20, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 20, 'y': 20, 'osr': 0}, 'autopush 0 at 8, autopull 0 at 32, in shifts left, out shifts left|    in isr, 32|    push noblock [3]|    jmp x!=y l5 [1]|    jmp l4|l4:|    jmp pin done|l5:|    mov x, y [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p248():
    in_(pins, 1)[1]
    in_(null, 31)
    mov(x, invert(null))
    label("done")
    jmp("done")

CASES.append((248, p248, 1, 30, 23, [4010479920, 2779096485, 2779096485], {'rx': [2147483648, 0], 'tx_left': 3, 'isr': 0, 'x': 4294967295, 'y': 23, 'osr': 0}, 'autopush 1 at 1, autopull 0 at 31, in shifts right, out shifts left|    in pins, 1 [1]|    in null, 31|    mov x, ~null|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=0)
def p249():
    pull(ifempty, noblock)[3]
    pull(noblock)[1]
    mov(osr, null)[3]
    in_(isr, 3)
    set(x, 8)
    out(null, 4)
    set(x, 9)[3]
    label("done")
    jmp("done")

CASES.append((249, p249, 0, 15, 15, [4294967295, 0, 4294967295], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 9, 'y': 15, 'osr': 0}, 'autopush 0 at 8, autopull 1 at 16, in shifts right, out shifts left|    pull ifempty noblock [3]|    pull noblock [1]|    mov osr, null [3]|    in isr, 3|    set x, 8|    out null, 4|    set x, 9 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p250():
    push(noblock)
    mov(x, invert(osr))[1]
    jmp("l7")[3]
    mov(x, invert(x))
    in_(isr, 16)
    in_(pins, 1)
    jmp(not_y, "l8")[3]
    label("l7")
    wait(1, pin, 0)
    label("l8")
    mov(osr, invert(isr))
    push(noblock)
    label("done")
    jmp("done")

CASES.append((250, p250, 1, 2, 21, [2147483649, 0, 0, 2160060194], {'rx': [0, 0], 'tx_left': 4, 'isr': 0, 'x': 4294967295, 'y': 21, 'osr': 4294967295}, 'autopush 1 at 8, autopull 0 at 32, in shifts left, out shifts right|    push noblock|    mov x, ~osr [1]|    jmp l7 [3]|    mov x, ~x|    in isr, 16|    in pins, 1|    jmp !y l8 [3]|l7:|    wait 1 pin 0|l8:|    mov osr, ~isr|    push noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=16, in_shiftdir=0, out_shiftdir=1)
def p251():
    mov(y, invert(y))
    out(null, 8)[3]
    set(y, 29)
    mov(y, invert(null))
    in_(y, 6)[3]
    in_(pins, 1)
    label("done")
    jmp("done")

CASES.append((251, p251, 0, 31, 15, [2779096485, 172965769, 2147483649], {'rx': [], 'tx_left': 3, 'isr': 126, 'x': 31, 'y': 4294967295, 'osr': 0}, 'autopush 1 at 8, autopull 0 at 16, in shifts left, out shifts right|    mov y, ~y|    out null, 8 [3]|    set y, 29|    mov y, ~null|    in y, 6 [3]|    in pins, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=0)
def p252():
    mov(isr, isr)
    jmp(pin, "l8")
    in_(null, 31)
    in_(y, 1)
    pull(noblock)
    in_(osr, 1)
    out(null, 30)[1]
    push(noblock)
    label("l8")
    mov(x, y)[3]
    in_(pins, 1)
    set(y, 10)
    push(iffull, noblock)
    pull(ifempty)
    label("done")
    jmp("done")

CASES.append((252, p252, 0, 1, 1, [0, 2779096485, 4294967295, 581246761], {'rx': [0, 1073741824], 'tx_left': 2, 'isr': 0, 'x': 1, 'y': 10, 'osr': 2779096485}, 'autopush 1 at 16, autopull 0 at 1, in shifts right, out shifts left|    mov isr, isr|    jmp pin l8|    in null, 31|    in y, 1|    pull noblock|    in osr, 1|    out null, 30 [1]|    push noblock|l8:|    mov x, y [3]|    in pins, 1|    set y, 10|    push iffull noblock|    pull ifempty block|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=5, in_shiftdir=0, out_shiftdir=0)
def p253():
    mov(x, invert(null))[1]
    out(null, 32)
    jmp(not_y, "l10")
    out(isr, 1)[3]
    in_(isr, 13)
    push(iffull, noblock)[3]
    in_(isr, 32)
    in_(pins, 1)[1]
    out(y, 4)[1]
    in_(x, 16)[1]
    label("l10")
    push(iffull)
    label("done")
    jmp("done")

CASES.append((253, p253, 0, 1, 24, [3149012079, 113424267, 4294967295], {'rx': [0], 'tx_left': 0, 'isr': 65535, 'x': 4294967295, 'y': 0, 'osr': 4294967295}, 'autopush 1 at 32, autopull 1 at 5, in shifts left, out shifts left|    mov x, ~null [1]|    out null, 32|    jmp !y l10|    out isr, 1 [3]|    in isr, 13|    push iffull noblock [3]|    in isr, 32|    in pins, 1 [1]|    out y, 4 [1]|    in x, 16 [1]|l10:|    push iffull block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p254():
    mov(osr, reverse(x))
    mov(isr, null)[3]
    jmp(x_dec, "l11")[3]
    set(x, 0)
    push()
    in_(isr, 3)
    in_(x, 16)[1]
    mov(osr, reverse(null))[1]
    mov(x, invert(y))[3]
    jmp("l11")
    out(isr, 4)
    label("l11")
    in_(x, 32)[3]
    label("done")
    jmp("done")

CASES.append((254, p254, 1, 14, 25, [0, 2779096485, 0], {'rx': [], 'tx_left': 3, 'isr': 13, 'x': 13, 'y': 25, 'osr': 1879048192}, 'autopush 0 at 16, autopull 0 at 1, in shifts right, out shifts right|    mov osr, ::x|    mov isr, null [3]|    jmp x-- l11 [3]|    set x, 0|    push block|    in isr, 3|    in x, 16 [1]|    mov osr, ::null [1]|    mov x, ~y [3]|    jmp l11|    out isr, 4|l11:|    in x, 32 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=False, pull_thresh=16, in_shiftdir=0, out_shiftdir=1)
def p255():
    push(iffull, noblock)[1]
    in_(x, 8)
    jmp(x_dec, "done")
    label("done")
    jmp("done")

CASES.append((255, p255, 1, 4, 25, [868642103], {'rx': [], 'tx_left': 1, 'isr': 4, 'x': 3, 'y': 25, 'osr': 0}, 'autopush 1 at 31, autopull 0 at 16, in shifts left, out shifts right|    push iffull noblock [1]|    in x, 8|    jmp x-- done|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p256():
    jmp(x_not_y, "done")[3]
    out(y, 4)
    in_(x, 32)[1]
    wait(0, pin, 0)
    push(noblock)
    wait(1, pin, 0)
    mov(x, invert(y))
    push(noblock)
    label("done")
    jmp("done")

CASES.append((256, p256, 1, 8, 18, [2779096485, 2147483649, 2147483649, 0], {'rx': [], 'tx_left': 4, 'isr': 0, 'x': 8, 'y': 18, 'osr': 0}, 'autopush 1 at 1, autopull 0 at 1, in shifts right, out shifts right|    jmp x!=y done [3]|    out y, 4|    in x, 32 [1]|    wait 0 pin 0|    push noblock|    wait 1 pin 0|    mov x, ~y|    push noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p257():
    out(x, 1)
    push(noblock)
    out(null, 8)
    in_(null, 32)
    label("done")
    jmp("done")

CASES.append((257, p257, 1, 9, 24, [2779096485, 2864561055, 4294967295], {'rx': [0], 'tx_left': 3, 'isr': 0, 'x': 0, 'y': 24, 'osr': 0}, 'autopush 0 at 1, autopull 0 at 32, in shifts right, out shifts left|    out x, 1|    push noblock|    out null, 8|    in null, 32|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=1)
def p258():
    mov(osr, reverse(null))
    out(null, 16)[3]
    mov(osr, reverse(null))
    push(noblock)
    jmp(not_y, "l6")
    in_(y, 8)
    label("l6")
    out(isr, 1)[1]
    label("done")
    jmp("done")

CASES.append((258, p258, 0, 23, 30, [3243341006], {'rx': [0], 'tx_left': 1, 'isr': 0, 'x': 23, 'y': 30, 'osr': 0}, 'autopush 0 at 1, autopull 0 at 1, in shifts left, out shifts right|    mov osr, ::null|    out null, 16 [3]|    mov osr, ::null|    push noblock|    jmp !y l6|    in y, 8|l6:|    out isr, 1 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=5, in_shiftdir=0, out_shiftdir=0)
def p259():
    mov(isr, y)[1]
    out(isr, 32)
    in_(null, 32)
    push(noblock)
    out(y, 4)[3]
    mov(isr, osr)
    in_(null, 32)
    set(x, 24)
    in_(null, 16)[3]
    set(x, 28)
    set(x, 4)[1]
    jmp(x_dec, "done")
    label("done")
    jmp("done")

CASES.append((259, p259, 1, 18, 20, [3541383200, 2147483649], {'rx': [0], 'tx_left': 2, 'isr': 0, 'x': 3, 'y': 0, 'osr': 0}, 'autopush 0 at 16, autopull 0 at 5, in shifts left, out shifts left|    mov isr, y [1]|    out isr, 32|    in null, 32|    push noblock|    out y, 4 [3]|    mov isr, osr|    in null, 32|    set x, 24|    in null, 16 [3]|    set x, 28|    set x, 4 [1]|    jmp x-- done|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_12: %d programs, %d different" % (len(CASES), different))
