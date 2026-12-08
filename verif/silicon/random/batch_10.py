# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_10.py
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


@rp2.asm_pio(autopush=True, push_thresh=16, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p200():
    pull(ifempty)[3]
    set(y, 9)[1]
    in_(y, 1)[1]
    mov(isr, reverse(osr))
    jmp(x_not_y, "l7")
    pull(noblock)[3]
    pull()
    label("l7")
    in_(isr, 31)
    label("done")
    jmp("done")

CASES.append((200, p200, 0, 6, 29, [2779096485], {'rx': [1263225675], 'tx_left': 0, 'isr': 0, 'x': 6, 'y': 9, 'osr': 2779096485}, 'autopush 1 at 16, autopull 0 at 32, in shifts right, out shifts left|    pull ifempty block [3]|    set y, 9 [1]|    in y, 1 [1]|    mov isr, ::osr|    jmp x!=y l7|    pull noblock [3]|    pull block|l7:|    in isr, 31|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=False, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p201():
    jmp("l3")
    wait(1, gpio, 15)[3]
    in_(y, 1)[3]
    label("l3")
    set(x, 8)[1]
    set(x, 31)[1]
    in_(pins, 1)
    label("done")
    jmp("done")

CASES.append((201, p201, 1, 9, 14, [3307093726, 2779096485, 4294967295, 1937759942], {'rx': [], 'tx_left': 4, 'isr': 1, 'x': 31, 'y': 14, 'osr': 0}, 'autopush 1 at 16, autopull 0 at 16, in shifts left, out shifts left|    jmp l3|    wait 1 gpio 15 [3]|    in y, 1 [3]|l3:|    set x, 8 [1]|    set x, 31 [1]|    in pins, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p202():
    in_(y, 1)
    out(null, 16)
    out(x, 32)
    out(isr, 1)[1]
    push()
    mov(x, null)
    in_(null, 1)
    pull(ifempty, noblock)
    label("done")
    jmp("done")

CASES.append((202, p202, 1, 9, 0, [1510192693, 0], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 32, autopull 1 at 16, in shifts right, out shifts right|    in y, 1|    out null, 16|    out x, 32|    out isr, 1 [1]|    push block|    mov x, null|    in null, 1|    pull ifempty noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=5, in_shiftdir=0, out_shiftdir=1)
def p203():
    in_(y, 3)[3]
    pull()
    jmp(not_x, "l5")
    push()
    jmp(y_dec, "done")
    label("l5")
    jmp(x_dec, "done")
    label("done")
    jmp("done")

CASES.append((203, p203, 1, 0, 26, [269962144, 2517812885, 2779096485, 2236714420], {'rx': [], 'tx_left': 3, 'isr': 2, 'x': 4294967295, 'y': 26, 'osr': 269962144}, 'autopush 0 at 32, autopull 0 at 5, in shifts left, out shifts right|    in y, 3 [3]|    pull block|    jmp !x l5|    push block|    jmp y-- done|l5:|    jmp x-- done|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p204():
    mov(isr, reverse(null))
    pull(ifempty)
    mov(y, x)[3]
    in_(pins, 1)
    jmp(x_dec, "l8")
    set(x, 27)
    wait(0, gpio, 15)
    in_(x, 32)[1]
    label("l8")
    wait(1, pin, 0)[3]
    pull(noblock)[1]
    in_(y, 30)
    label("done")
    jmp("done")

CASES.append((204, p204, 0, 25, 26, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 25, 'y': 26, 'osr': 0}, 'autopush 1 at 32, autopull 1 at 31, in shifts left, out shifts right|    mov isr, ::null|    pull ifempty block|    mov y, x [3]|    in pins, 1|    jmp x-- l8|    set x, 27|    wait 0 gpio 15|    in x, 32 [1]|l8:|    wait 1 pin 0 [3]|    pull noblock [1]|    in y, 30|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=1)
def p205():
    out(y, 16)
    jmp(not_x, "done")[3]
    mov(osr, invert(null))
    mov(osr, invert(isr))[1]
    jmp(not_osre, "l5")
    label("l5")
    push()[1]
    mov(x, reverse(osr))[1]
    pull(ifempty)
    jmp("done")
    label("done")
    jmp("done")

CASES.append((205, p205, 0, 3, 21, [2932460321, 0], {'rx': [0], 'tx_left': 2, 'isr': 0, 'x': 4294967295, 'y': 0, 'osr': 4294967295}, 'autopush 0 at 32, autopull 0 at 1, in shifts left, out shifts right|    out y, 16|    jmp !x done [3]|    mov osr, ~null|    mov osr, ~isr [1]|    jmp !osre l5|l5:|    push block [1]|    mov x, ::osr [1]|    pull ifempty block|    jmp done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p206():
    push(noblock)[1]
    in_(x, 3)
    in_(isr, 31)
    pull()[1]
    set(x, 30)
    label("done")
    jmp("done")

CASES.append((206, p206, 0, 23, 7, [0, 2779096485, 2147483649, 807522078], {'rx': [0], 'tx_left': 3, 'isr': 3221225473, 'x': 30, 'y': 7, 'osr': 0}, 'autopush 0 at 16, autopull 1 at 32, in shifts right, out shifts left|    push noblock [1]|    in x, 3|    in isr, 31|    pull block [1]|    set x, 30|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p207():
    wait(0, gpio, 15)
    in_(osr, 8)
    mov(x, isr)[1]
    mov(y, reverse(x))
    out(null, 16)
    mov(x, invert(osr))
    out(y, 4)
    label("done")
    jmp("done")

CASES.append((207, p207, 1, 1, 21, [2695865619], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 1, 'y': 21, 'osr': 0}, 'autopush 1 at 8, autopull 0 at 32, in shifts left, out shifts left|    wait 0 gpio 15|    in osr, 8|    mov x, isr [1]|    mov y, ::x|    out null, 16|    mov x, ~osr|    out y, 4|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=5, in_shiftdir=1, out_shiftdir=1)
def p208():
    in_(isr, 16)[1]
    set(y, 5)[1]
    push()
    mov(isr, null)
    pull()[1]
    out(null, 4)[1]
    set(y, 5)
    mov(y, reverse(null))
    jmp(x_not_y, "l10")
    jmp(not_x, "done")[3]
    label("l10")
    jmp(pin, "done")
    in_(y, 8)
    label("done")
    jmp("done")

CASES.append((208, p208, 0, 19, 9, [3376233187, 1961392518, 3222265271, 2147483649], {'rx': [0], 'tx_left': 3, 'isr': 0, 'x': 19, 'y': 0, 'osr': 211014574}, 'autopush 1 at 32, autopull 1 at 5, in shifts right, out shifts right|    in isr, 16 [1]|    set y, 5 [1]|    push block|    mov isr, null|    pull block [1]|    out null, 4 [1]|    set y, 5|    mov y, ::null|    jmp x!=y l10|    jmp !x done [3]|l10:|    jmp pin done|    in y, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p209():
    push()
    in_(x, 16)
    mov(y, reverse(null))
    label("done")
    jmp("done")

CASES.append((209, p209, 1, 0, 19, [], {'rx': [0, 0], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 1 at 16, autopull 0 at 32, in shifts right, out shifts right|    push block|    in x, 16|    mov y, ::null|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p210():
    mov(x, invert(x))
    in_(y, 1)
    set(y, 13)
    out(y, 1)[1]
    out(isr, 16)[3]
    pull(ifempty)
    push()
    in_(pins, 1)[3]
    in_(null, 25)[3]
    in_(null, 28)
    in_(y, 1)[1]
    pull(noblock)
    jmp(not_y, "done")
    label("done")
    jmp("done")

CASES.append((210, p210, 1, 8, 19, [1789582372, 2953191349, 2676070442, 4294967295], {'rx': [54613], 'tx_left': 2, 'isr': 0, 'x': 4294967287, 'y': 0, 'osr': 2953191349}, 'autopush 0 at 31, autopull 1 at 32, in shifts right, out shifts left|    mov x, ~x|    in y, 1|    set y, 13|    out y, 1 [1]|    out isr, 16 [3]|    pull ifempty block|    push block|    in pins, 1 [3]|    in null, 25 [3]|    in null, 28|    in y, 1 [1]|    pull noblock|    jmp !y done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p211():
    jmp(y_dec, "l4")
    out(y, 32)[3]
    in_(pins, 1)
    jmp(not_x, "l6")
    label("l4")
    mov(y, invert(x))
    pull()
    label("l6")
    in_(pins, 1)
    mov(x, isr)
    label("done")
    jmp("done")

CASES.append((211, p211, 1, 2, 28, [1020478110, 2147483649, 2147483649, 3450505907], {'rx': [], 'tx_left': 3, 'isr': 2147483648, 'x': 2147483648, 'y': 4294967293, 'osr': 1020478110}, 'autopush 0 at 32, autopull 0 at 32, in shifts right, out shifts right|    jmp y-- l4|    out y, 32 [3]|    in pins, 1|    jmp !x l6|l4:|    mov y, ~x|    pull block|l6:|    in pins, 1|    mov x, isr|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p212():
    out(y, 1)[3]
    in_(pins, 1)
    jmp(x_dec, "l3")
    label("l3")
    set(x, 17)[1]
    wait(1, gpio, 15)[3]
    in_(null, 8)[3]
    label("done")
    jmp("done")

CASES.append((212, p212, 0, 16, 1, [4294967295, 4294967295], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 17, 'y': 0, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 16, in shifts right, out shifts right|    out y, 1 [3]|    in pins, 1|    jmp x-- l3|l3:|    set x, 17 [1]|    wait 1 gpio 15 [3]|    in null, 8 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p213():
    set(y, 6)[3]
    in_(x, 1)
    set(x, 0)[1]
    out(isr, 32)
    mov(x, null)[3]
    push(noblock)
    wait(0, pin, 0)
    push()
    in_(y, 16)[3]
    label("done")
    jmp("done")

CASES.append((213, p213, 0, 6, 20, [1154298117], {'rx': [1154298117, 0], 'tx_left': 0, 'isr': 393216, 'x': 0, 'y': 6, 'osr': 0}, 'autopush 0 at 32, autopull 1 at 1, in shifts right, out shifts right|    set y, 6 [3]|    in x, 1|    set x, 0 [1]|    out isr, 32|    mov x, null [3]|    push noblock|    wait 0 pin 0|    push block|    in y, 16 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p214():
    out(null, 4)
    in_(isr, 1)
    in_(isr, 3)
    in_(x, 3)[1]
    out(null, 1)
    label("done")
    jmp("done")

CASES.append((214, p214, 1, 21, 28, [4294967295, 3587478355, 2779096485], {'rx': [], 'tx_left': 2, 'isr': 5, 'x': 21, 'y': 28, 'osr': 4294967264}, 'autopush 0 at 8, autopull 1 at 16, in shifts left, out shifts left|    out null, 4|    in isr, 1|    in isr, 3|    in x, 3 [1]|    out null, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=16, in_shiftdir=1, out_shiftdir=0)
def p215():
    jmp("l4")
    jmp(not_y, "l2")
    label("l2")
    mov(osr, osr)[1]
    pull(ifempty, noblock)
    label("l4")
    mov(x, invert(null))
    label("done")
    jmp("done")

CASES.append((215, p215, 1, 19, 19, [2147483649, 2779096485, 2779096485, 2147483649], {'rx': [], 'tx_left': 4, 'isr': 0, 'x': 4294967295, 'y': 19, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 16, in shifts right, out shifts left|    jmp l4|    jmp !y l2|l2:|    mov osr, osr [1]|    pull ifempty noblock|l4:|    mov x, ~null|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=8, in_shiftdir=1, out_shiftdir=0)
def p216():
    jmp(x_dec, "l2")
    in_(x, 3)[3]
    label("l2")
    set(x, 22)
    push(noblock)[1]
    pull(ifempty, noblock)
    mov(isr, x)[1]
    set(x, 6)
    push(iffull)
    mov(osr, reverse(x))
    label("done")
    jmp("done")

CASES.append((216, p216, 0, 20, 20, [0], {'rx': [0], 'tx_left': 0, 'isr': 22, 'x': 6, 'y': 20, 'osr': 1610612736}, 'autopush 0 at 31, autopull 0 at 8, in shifts right, out shifts left|    jmp x-- l2|    in x, 3 [3]|l2:|    set x, 22|    push noblock [1]|    pull ifempty noblock|    mov isr, x [1]|    set x, 6|    push iffull block|    mov osr, ::x|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=0)
def p217():
    push(iffull, noblock)
    pull()
    mov(osr, y)
    in_(x, 1)[1]
    in_(isr, 3)
    pull(noblock)
    out(null, 16)[3]
    jmp(pin, "done")
    set(y, 25)[1]
    mov(isr, isr)
    label("done")
    jmp("done")

CASES.append((217, p217, 0, 11, 23, [0, 4294967295, 2779096485], {'rx': [], 'tx_left': 2, 'isr': 9, 'x': 11, 'y': 25, 'osr': 1507328}, 'autopush 0 at 16, autopull 1 at 31, in shifts left, out shifts left|    push iffull noblock|    pull block|    mov osr, y|    in x, 1 [1]|    in isr, 3|    pull noblock|    out null, 16 [3]|    jmp pin done|    set y, 25 [1]|    mov isr, isr|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=1)
def p218():
    in_(isr, 32)[1]
    set(y, 11)
    out(isr, 32)[1]
    in_(isr, 8)[1]
    in_(pins, 1)[1]
    jmp(not_osre, "l7")
    set(x, 19)[1]
    label("l7")
    in_(null, 3)
    jmp(pin, "done")
    label("done")
    jmp("done")

CASES.append((218, p218, 1, 22, 12, [], {'rx': [0, 0, 2147483648, 0], 'tx_left': 0, 'isr': 0, 'x': 19, 'y': 11, 'osr': 0}, 'autopush 1 at 1, autopull 0 at 5, in shifts right, out shifts right|    in isr, 32 [1]|    set y, 11|    out isr, 32 [1]|    in isr, 8 [1]|    in pins, 1 [1]|    jmp !osre l7|    set x, 19 [1]|l7:|    in null, 3|    jmp pin done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p219():
    set(x, 23)
    mov(osr, x)[3]
    in_(isr, 31)[1]
    wait(1, pin, 0)
    in_(x, 3)
    out(y, 16)
    in_(null, 28)[1]
    set(y, 18)
    mov(isr, x)
    in_(null, 16)[3]
    pull(ifempty, noblock)[1]
    label("done")
    jmp("done")

CASES.append((219, p219, 0, 3, 7, [2016113543], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 23, 'y': 7, 'osr': 23}, 'autopush 0 at 8, autopull 1 at 31, in shifts right, out shifts right|    set x, 23|    mov osr, x [3]|    in isr, 31 [1]|    wait 1 pin 0|    in x, 3|    out y, 16|    in null, 28 [1]|    set y, 18|    mov isr, x|    in null, 16 [3]|    pull ifempty noblock [1]|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_10: %d programs, %d different" % (len(CASES), different))
