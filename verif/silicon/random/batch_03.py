# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_03.py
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


@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p60():
    in_(osr, 3)[1]
    out(isr, 8)
    out(y, 32)[3]
    set(y, 16)[1]
    out(x, 4)
    out(x, 1)
    mov(x, reverse(y))[1]
    label("done")
    jmp("done")

CASES.append((60, p60, 0, 7, 2, [0], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 134217728, 'y': 16, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 32, in shifts right, out shifts left|    in osr, 3 [1]|    out isr, 8|    out y, 32 [3]|    set y, 16 [1]|    out x, 4|    out x, 1|    mov x, ::y [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=0)
def p61():
    jmp(pin, "done")[3]
    push(iffull, noblock)[1]
    mov(y, invert(osr))[1]
    mov(y, invert(osr))
    set(x, 0)[3]
    in_(null, 1)
    mov(isr, invert(isr))[1]
    label("done")
    jmp("done")

CASES.append((61, p61, 0, 1, 23, [], {'rx': [], 'tx_left': 0, 'isr': 4294967295, 'x': 0, 'y': 4294967295, 'osr': 0}, 'autopush 0 at 31, autopull 0 at 1, in shifts right, out shifts left|    jmp pin done [3]|    push iffull noblock [1]|    mov y, ~osr [1]|    mov y, ~osr|    set x, 0 [3]|    in null, 1|    mov isr, ~isr [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p62():
    pull(ifempty)
    in_(isr, 31)
    set(x, 14)[1]
    in_(x, 32)
    out(isr, 8)
    out(null, 4)
    mov(y, reverse(null))
    mov(osr, isr)[1]
    jmp(y_dec, "l9")
    label("l9")
    jmp(pin, "done")
    label("done")
    jmp("done")

CASES.append((62, p62, 1, 9, 1, [2224865647, 4294967295, 2779096485], {'rx': [0, 14], 'tx_left': 2, 'isr': 111, 'x': 14, 'y': 4294967295, 'osr': 111}, 'autopush 1 at 8, autopull 0 at 31, in shifts left, out shifts right|    pull ifempty block|    in isr, 31|    set x, 14 [1]|    in x, 32|    out isr, 8|    out null, 4|    mov y, ::null|    mov osr, isr [1]|    jmp y-- l9|l9:|    jmp pin done|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p63():
    mov(x, invert(x))
    pull(ifempty, noblock)
    out(null, 4)
    set(y, 21)[3]
    in_(null, 31)
    set(y, 22)[3]
    label("done")
    jmp("done")

CASES.append((63, p63, 1, 18, 1, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 4294967277, 'y': 22, 'osr': 4294966992}, 'autopush 1 at 31, autopull 0 at 31, in shifts right, out shifts left|    mov x, ~x|    pull ifempty noblock|    out null, 4|    set y, 21 [3]|    in null, 31|    set y, 22 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p64():
    wait(0, pin, 0)
    out(x, 16)
    pull(ifempty, noblock)[1]
    out(isr, 11)[1]
    label("done")
    jmp("done")

CASES.append((64, p64, 0, 16, 19, [2818027774], {'rx': [], 'tx_left': 0, 'isr': 254, 'x': 0, 'y': 19, 'osr': 1375990}, 'autopush 0 at 31, autopull 0 at 32, in shifts left, out shifts right|    wait 0 pin 0|    out x, 16|    pull ifempty noblock [1]|    out isr, 11 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p65():
    in_(y, 8)[3]
    mov(isr, reverse(null))
    wait(1, pin, 0)
    in_(null, 32)
    mov(osr, x)[3]
    in_(y, 31)
    jmp(pin, "l7")[3]
    label("l7")
    push(noblock)
    in_(y, 32)
    out(x, 1)[1]
    label("done")
    jmp("done")

CASES.append((65, p65, 0, 27, 18, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 27, 'y': 18, 'osr': 0}, 'autopush 1 at 32, autopull 1 at 31, in shifts left, out shifts right|    in y, 8 [3]|    mov isr, ::null|    wait 1 pin 0|    in null, 32|    mov osr, x [3]|    in y, 31|    jmp pin l7 [3]|l7:|    push noblock|    in y, 32|    out x, 1 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=True, pull_thresh=1, in_shiftdir=1, out_shiftdir=0)
def p66():
    out(x, 8)[1]
    set(x, 14)
    out(isr, 32)[3]
    pull(noblock)
    mov(y, reverse(x))[1]
    pull(ifempty, noblock)
    jmp(pin, "l7")
    label("l7")
    push(noblock)
    jmp(pin, "l9")[1]
    label("l9")
    wait(1, gpio, 15)
    jmp(not_y, "done")
    push(iffull, noblock)
    jmp(not_x, "done")
    label("done")
    jmp("done")

CASES.append((66, p66, 0, 14, 25, [3012800142], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 14, 'y': 25, 'osr': 2477690368}, 'autopush 1 at 5, autopull 1 at 1, in shifts right, out shifts left|    out x, 8 [1]|    set x, 14|    out isr, 32 [3]|    pull noblock|    mov y, ::x [1]|    pull ifempty noblock|    jmp pin l7|l7:|    push noblock|    jmp pin l9 [1]|l9:|    wait 1 gpio 15|    jmp !y done|    push iffull noblock|    jmp !x done|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=0)
def p67():
    out(y, 4)[1]
    pull(ifempty)[3]
    out(null, 4)[3]
    push()
    push(noblock)
    in_(y, 15)
    out(x, 4)
    wait(1, gpio, 15)
    pull(ifempty)
    in_(y, 1)
    mov(osr, reverse(null))
    out(null, 8)
    mov(isr, reverse(y))[3]
    label("done")
    jmp("done")

CASES.append((67, p67, 0, 17, 21, [0, 0], {'rx': [0, 0], 'tx_left': 1, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 1 at 31, autopull 1 at 16, in shifts right, out shifts left|    out y, 4 [1]|    pull ifempty block [3]|    out null, 4 [3]|    push block|    push noblock|    in y, 15|    out x, 4|    wait 1 gpio 15|    pull ifempty block|    in y, 1|    mov osr, ::null|    out null, 8|    mov isr, ::y [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p68():
    out(isr, 16)
    set(y, 12)[1]
    mov(isr, x)
    label("done")
    jmp("done")

CASES.append((68, p68, 0, 7, 14, [3925458939, 2147483649], {'rx': [], 'tx_left': 2, 'isr': 7, 'x': 7, 'y': 12, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 31, in shifts left, out shifts right|    out isr, 16|    set y, 12 [1]|    mov isr, x|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p69():
    in_(pins, 1)
    in_(null, 16)[1]
    push(iffull, noblock)
    mov(x, invert(osr))
    jmp(y_dec, "l6")
    set(x, 8)
    label("l6")
    pull()
    jmp(not_y, "l8")[3]
    label("l8")
    out(isr, 4)[3]
    jmp(not_osre, "done")
    label("done")
    jmp("done")

CASES.append((69, p69, 0, 16, 4, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 4294967295, 'y': 3, 'osr': 0}, 'autopush 0 at 1, autopull 0 at 32, in shifts right, out shifts right|    in pins, 1|    in null, 16 [1]|    push iffull noblock|    mov x, ~osr|    jmp y-- l6|    set x, 8|l6:|    pull block|    jmp !y l8 [3]|l8:|    out isr, 4 [3]|    jmp !osre done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p70():
    in_(y, 32)[3]
    out(y, 32)[3]
    jmp(pin, "l9")
    in_(osr, 8)[3]
    set(x, 3)
    mov(osr, isr)[3]
    in_(x, 3)[3]
    out(null, 4)[3]
    in_(pins, 1)
    label("l9")
    pull(noblock)
    out(x, 4)
    in_(y, 16)
    label("done")
    jmp("done")

CASES.append((70, p70, 1, 31, 23, [4294967295, 4294967295, 218991017], {'rx': [], 'tx_left': 2, 'isr': 1507328, 'x': 15, 'y': 0, 'osr': 268435455}, 'autopush 0 at 16, autopull 0 at 32, in shifts left, out shifts right|    in y, 32 [3]|    out y, 32 [3]|    jmp pin l9|    in osr, 8 [3]|    set x, 3|    mov osr, isr [3]|    in x, 3 [3]|    out null, 4 [3]|    in pins, 1|l9:|    pull noblock|    out x, 4|    in y, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=0)
def p71():
    push()
    out(x, 3)
    push(noblock)
    out(y, 4)
    in_(isr, 32)
    out(x, 16)
    in_(isr, 3)[1]
    set(x, 15)
    out(null, 16)[3]
    push(noblock)
    in_(isr, 1)
    label("done")
    jmp("done")

CASES.append((71, p71, 1, 22, 28, [1354567598, 2147483649, 2147483649, 3097417913], {'rx': [0, 0, 0], 'tx_left': 2, 'isr': 0, 'x': 15, 'y': 8, 'osr': 2147483649}, 'autopush 0 at 32, autopull 1 at 31, in shifts left, out shifts left|    push block|    out x, 3|    push noblock|    out y, 4|    in isr, 32|    out x, 16|    in isr, 3 [1]|    set x, 15|    out null, 16 [3]|    push noblock|    in isr, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=0)
def p72():
    mov(osr, invert(x))
    in_(y, 24)
    jmp(pin, "l5")
    in_(osr, 32)
    mov(y, x)
    label("l5")
    pull()
    label("done")
    jmp("done")

CASES.append((72, p72, 0, 8, 26, [3425807780, 2779096485], {'rx': [], 'tx_left': 1, 'isr': 4294967287, 'x': 8, 'y': 8, 'osr': 3425807780}, 'autopush 0 at 32, autopull 0 at 1, in shifts left, out shifts left|    mov osr, ~x|    in y, 24|    jmp pin l5|    in osr, 32|    mov y, x|l5:|    pull block|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p73():
    out(isr, 8)[1]
    mov(y, reverse(osr))
    jmp(x_dec, "l6")
    set(y, 4)[3]
    set(x, 9)
    out(null, 4)
    label("l6")
    push()
    push()
    label("done")
    jmp("done")

CASES.append((73, p73, 1, 19, 8, [], {'rx': [0, 0], 'tx_left': 0, 'isr': 0, 'x': 18, 'y': 0, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 31, in shifts right, out shifts left|    out isr, 8 [1]|    mov y, ::osr|    jmp x-- l6|    set y, 4 [3]|    set x, 9|    out null, 4|l6:|    push block|    push block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p74():
    out(null, 4)
    jmp(not_y, "l2")[1]
    label("l2")
    jmp("l3")[3]
    label("l3")
    set(x, 15)
    pull(noblock)[1]
    in_(isr, 3)
    wait(1, pin, 0)
    jmp(not_y, "l8")
    label("l8")
    mov(osr, isr)[3]
    label("done")
    jmp("done")

CASES.append((74, p74, 1, 5, 29, [4294967295, 0], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 15, 'y': 29, 'osr': 0}, 'autopush 0 at 8, autopull 0 at 31, in shifts right, out shifts left|    out null, 4|    jmp !y l2 [1]|l2:|    jmp l3 [3]|l3:|    set x, 15|    pull noblock [1]|    in isr, 3|    wait 1 pin 0|    jmp !y l8|l8:|    mov osr, isr [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=0)
def p75():
    push(noblock)[3]
    in_(isr, 3)[1]
    in_(null, 32)
    out(x, 8)[1]
    pull()[3]
    push(iffull, noblock)
    set(x, 17)[3]
    jmp(not_x, "done")[3]
    mov(osr, reverse(x))
    label("done")
    jmp("done")

CASES.append((75, p75, 0, 27, 31, [2779096485, 1253081330, 0], {'rx': [0, 0], 'tx_left': 1, 'isr': 0, 'x': 17, 'y': 31, 'osr': 2281701376}, 'autopush 1 at 5, autopull 1 at 16, in shifts right, out shifts left|    push noblock [3]|    in isr, 3 [1]|    in null, 32|    out x, 8 [1]|    pull block [3]|    push iffull noblock|    set x, 17 [3]|    jmp !x done [3]|    mov osr, ::x|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p76():
    in_(isr, 1)
    in_(y, 3)[3]
    out(isr, 4)
    jmp("done")[3]
    label("done")
    jmp("done")

CASES.append((76, p76, 1, 21, 8, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 21, 'y': 8, 'osr': 0}, 'autopush 0 at 31, autopull 0 at 32, in shifts right, out shifts right|    in isr, 1|    in y, 3 [3]|    out isr, 4|    jmp done [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=8, in_shiftdir=1, out_shiftdir=1)
def p77():
    in_(pins, 1)[3]
    jmp(not_osre, "l2")
    label("l2")
    in_(y, 8)[1]
    out(x, 1)
    label("done")
    jmp("done")

CASES.append((77, p77, 1, 29, 13, [0, 4294967295, 0], {'rx': [], 'tx_left': 3, 'isr': 226492416, 'x': 0, 'y': 13, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 8, in shifts right, out shifts right|    in pins, 1 [3]|    jmp !osre l2|l2:|    in y, 8 [1]|    out x, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=8, in_shiftdir=1, out_shiftdir=1)
def p78():
    jmp(y_dec, "done")[1]
    in_(y, 3)[3]
    set(y, 24)[1]
    in_(null, 8)
    out(null, 32)
    in_(null, 3)[1]
    jmp(x_dec, "done")[1]
    in_(x, 31)
    jmp(not_y, "done")
    in_(x, 32)[1]
    label("done")
    jmp("done")

CASES.append((78, p78, 1, 17, 26, [2871826429, 2147483649, 4294967295], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 17, 'y': 25, 'osr': 0}, 'autopush 0 at 31, autopull 0 at 8, in shifts right, out shifts right|    jmp y-- done [1]|    in y, 3 [3]|    set y, 24 [1]|    in null, 8|    out null, 32|    in null, 3 [1]|    jmp x-- done [1]|    in x, 31|    jmp !y done|    in x, 32 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=False, pull_thresh=16, in_shiftdir=0, out_shiftdir=1)
def p79():
    jmp(x_not_y, "l4")
    out(y, 4)
    wait(0, pin, 0)
    pull()
    label("l4")
    wait(1, gpio, 15)
    push(iffull)
    jmp(pin, "done")
    label("done")
    jmp("done")

CASES.append((79, p79, 0, 22, 20, [262780447, 4294967295, 4294967295], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 22, 'y': 20, 'osr': 0}, 'autopush 1 at 5, autopull 0 at 16, in shifts left, out shifts right|    jmp x!=y l4|    out y, 4|    wait 0 pin 0|    pull block|l4:|    wait 1 gpio 15|    push iffull block|    jmp pin done|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_03: %d programs, %d different" % (len(CASES), different))
