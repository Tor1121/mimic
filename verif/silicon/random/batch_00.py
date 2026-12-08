# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_00.py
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


@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p0():
    jmp(not_x, "l4")[1]
    out(isr, 1)[1]
    jmp(pin, "l4")[3]
    mov(x, reverse(null))
    label("l4")
    push(iffull)
    label("done")
    jmp("done")

CASES.append((0, p0, 0, 27, 1, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 1, 'osr': 0}, 'autopush 0 at 1, autopull 0 at 5, in shifts right, out shifts left|    jmp !x l4 [1]|    out isr, 1 [1]|    jmp pin l4 [3]|    mov x, ::null|l4:|    push iffull block|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p1():
    out(y, 4)
    mov(isr, isr)[3]
    set(x, 11)
    jmp(x_not_y, "l10")[3]
    mov(y, invert(null))[3]
    set(y, 25)[3]
    mov(osr, isr)[1]
    pull(noblock)
    jmp(not_x, "l9")[3]
    label("l9")
    mov(isr, reverse(x))[1]
    label("l10")
    jmp(pin, "done")
    label("done")
    jmp("done")

CASES.append((1, p1, 1, 0, 24, [0, 3309371709, 3951741134, 997188871], {'rx': [], 'tx_left': 4, 'isr': 0, 'x': 11, 'y': 0, 'osr': 0}, 'autopush 1 at 8, autopull 0 at 31, in shifts left, out shifts right|    out y, 4|    mov isr, isr [3]|    set x, 11|    jmp x!=y l10 [3]|    mov y, ~null [3]|    set y, 25 [3]|    mov osr, isr [1]|    pull noblock|    jmp !x l9 [3]|l9:|    mov isr, ::x [1]|l10:|    jmp pin done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p2():
    push()
    push(iffull, noblock)[1]
    mov(osr, invert(x))[3]
    out(null, 32)
    mov(y, x)[3]
    mov(isr, x)
    mov(osr, null)
    in_(isr, 8)
    jmp(x_dec, "l10")[3]
    set(y, 18)[1]
    label("l10")
    pull()
    label("done")
    jmp("done")

CASES.append((2, p2, 0, 1, 25, [4294967295, 2779096485, 3864691017], {'rx': [0], 'tx_left': 2, 'isr': 16777216, 'x': 0, 'y': 1, 'osr': 4294967295}, 'autopush 0 at 32, autopull 0 at 5, in shifts right, out shifts left|    push block|    push iffull noblock [1]|    mov osr, ~x [3]|    out null, 32|    mov y, x [3]|    mov isr, x|    mov osr, null|    in isr, 8|    jmp x-- l10 [3]|    set y, 18 [1]|l10:|    pull block|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p3():
    out(isr, 15)[3]
    out(x, 26)[3]
    mov(osr, null)
    set(x, 19)
    mov(isr, invert(y))[1]
    label("done")
    jmp("done")

CASES.append((3, p3, 0, 24, 12, [0, 0, 4294967295, 4132622344], {'rx': [], 'tx_left': 4, 'isr': 4294967283, 'x': 19, 'y': 12, 'osr': 0}, 'autopush 1 at 16, autopull 0 at 32, in shifts left, out shifts left|    out isr, 15 [3]|    out x, 26 [3]|    mov osr, null|    set x, 19|    mov isr, ~y [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=1)
def p4():
    mov(y, reverse(x))[1]
    in_(null, 8)[3]
    mov(isr, y)
    mov(y, invert(isr))
    in_(pins, 1)[1]
    set(y, 31)[3]
    in_(osr, 1)
    wait(0, pin, 0)
    label("done")
    jmp("done")

CASES.append((4, p4, 0, 20, 2, [2779096485, 2779096485, 4294967295, 3725539751], {'rx': [], 'tx_left': 4, 'isr': 2684354560, 'x': 20, 'y': 31, 'osr': 0}, 'autopush 1 at 31, autopull 0 at 1, in shifts left, out shifts right|    mov y, ::x [1]|    in null, 8 [3]|    mov isr, y|    mov y, ~isr|    in pins, 1 [1]|    set y, 31 [3]|    in osr, 1|    wait 0 pin 0|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=1)
def p5():
    mov(y, invert(x))[3]
    push()[3]
    in_(pins, 1)
    in_(y, 16)
    jmp("l7")
    push(iffull)
    in_(isr, 3)
    label("l7")
    out(y, 11)
    out(isr, 32)
    label("done")
    jmp("done")

CASES.append((5, p5, 1, 4, 4, [4294967295, 0, 2779096485], {'rx': [0, 2147483648, 4294639616], 'tx_left': 3, 'isr': 0, 'x': 4, 'y': 0, 'osr': 0}, 'autopush 1 at 1, autopull 0 at 5, in shifts right, out shifts right|    mov y, ~x [3]|    push block [3]|    in pins, 1|    in y, 16|    jmp l7|    push iffull block|    in isr, 3|l7:|    out y, 11|    out isr, 32|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p6():
    jmp(not_y, "done")
    in_(isr, 8)
    in_(pins, 1)
    jmp(not_osre, "l4")[3]
    label("l4")
    push()
    jmp(x_dec, "l7")[3]
    mov(isr, null)
    label("l7")
    out(x, 4)
    label("done")
    jmp("done")

CASES.append((6, p6, 0, 18, 22, [2779096485], {'rx': [0], 'tx_left': 1, 'isr': 0, 'x': 0, 'y': 22, 'osr': 0}, 'autopush 0 at 5, autopull 0 at 31, in shifts right, out shifts right|    jmp !y done|    in isr, 8|    in pins, 1|    jmp !osre l4 [3]|l4:|    push block|    jmp x-- l7 [3]|    mov isr, null|l7:|    out x, 4|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p7():
    jmp(x_not_y, "l2")[3]
    set(x, 11)
    label("l2")
    set(y, 19)
    pull(noblock)
    mov(y, null)[3]
    mov(y, null)[1]
    out(x, 8)
    pull()
    out(isr, 16)
    wait(1, gpio, 15)[1]
    label("done")
    jmp("done")

CASES.append((7, p7, 0, 31, 0, [267669349, 4294967295, 4294967295, 2779096485], {'rx': [], 'tx_left': 2, 'isr': 65535, 'x': 15, 'y': 0, 'osr': 4294901760}, 'autopush 0 at 16, autopull 0 at 5, in shifts right, out shifts left|    jmp x!=y l2 [3]|    set x, 11|l2:|    set y, 19|    pull noblock|    mov y, null [3]|    mov y, null [1]|    out x, 8|    pull block|    out isr, 16|    wait 1 gpio 15 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p8():
    push(noblock)
    in_(null, 3)[1]
    in_(isr, 32)
    jmp(not_x, "done")
    out(y, 8)
    label("done")
    jmp("done")

CASES.append((8, p8, 0, 3, 31, [709437168, 2147483649, 0, 3850886433], {'rx': [0], 'tx_left': 4, 'isr': 0, 'x': 3, 'y': 0, 'osr': 0}, 'autopush 0 at 5, autopull 0 at 16, in shifts right, out shifts right|    push noblock|    in null, 3 [1]|    in isr, 32|    jmp !x done|    out y, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p9():
    out(y, 32)
    mov(x, invert(x))
    set(x, 28)
    set(y, 27)[1]
    wait(1, pin, 0)
    push()[1]
    push()
    in_(null, 3)[3]
    out(x, 2)[3]
    in_(y, 3)
    wait(0, pin, 0)
    push(iffull, noblock)
    out(isr, 1)
    label("done")
    jmp("done")

CASES.append((9, p9, 0, 4, 23, [4294967295, 0, 0, 2445161707], {'rx': [], 'tx_left': 4, 'isr': 0, 'x': 28, 'y': 27, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 5, in shifts right, out shifts left|    out y, 32|    mov x, ~x|    set x, 28|    set y, 27 [1]|    wait 1 pin 0|    push block [1]|    push block|    in null, 3 [3]|    out x, 2 [3]|    in y, 3|    wait 0 pin 0|    push iffull noblock|    out isr, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p10():
    pull()
    out(isr, 8)[3]
    out(isr, 8)[1]
    out(x, 18)[3]
    pull(noblock)
    set(y, 26)
    pull(noblock)
    in_(pins, 1)[1]
    push()[3]
    push(noblock)
    out(y, 19)
    out(y, 8)
    label("done")
    jmp("done")

CASES.append((10, p10, 1, 26, 19, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 26, 'y': 19, 'osr': 0}, 'autopush 0 at 31, autopull 0 at 31, in shifts left, out shifts right|    pull block|    out isr, 8 [3]|    out isr, 8 [1]|    out x, 18 [3]|    pull noblock|    set y, 26|    pull noblock|    in pins, 1 [1]|    push block [3]|    push noblock|    out y, 19|    out y, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=True, pull_thresh=8, in_shiftdir=1, out_shiftdir=0)
def p11():
    wait(0, pin, 0)[3]
    jmp(y_dec, "done")
    in_(null, 3)[3]
    pull(ifempty)
    push(iffull)
    label("done")
    jmp("done")

CASES.append((11, p11, 0, 10, 19, [321627648, 3567733080], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 10, 'y': 18, 'osr': 321627648}, 'autopush 0 at 1, autopull 1 at 8, in shifts right, out shifts left|    wait 0 pin 0 [3]|    jmp y-- done|    in null, 3 [3]|    pull ifempty block|    push iffull block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p12():
    out(null, 16)[3]
    out(isr, 32)
    pull(ifempty, noblock)
    mov(x, reverse(null))[1]
    set(x, 17)
    jmp(x_dec, "done")[3]
    mov(y, invert(isr))[3]
    wait(0, pin, 0)
    in_(null, 1)
    pull()[1]
    in_(pins, 1)
    jmp("l12")
    label("l12")
    out(isr, 22)
    label("done")
    jmp("done")

CASES.append((12, p12, 0, 31, 28, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 16, 'y': 28, 'osr': 31}, 'autopush 0 at 5, autopull 0 at 1, in shifts right, out shifts right|    out null, 16 [3]|    out isr, 32|    pull ifempty noblock|    mov x, ::null [1]|    set x, 17|    jmp x-- done [3]|    mov y, ~isr [3]|    wait 0 pin 0|    in null, 1|    pull block [1]|    in pins, 1|    jmp l12|l12:|    out isr, 22|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p13():
    in_(y, 31)[3]
    out(isr, 8)[1]
    push(noblock)
    jmp("l7")
    mov(isr, isr)
    mov(y, x)[1]
    wait(0, pin, 0)
    label("l7")
    jmp(not_osre, "done")
    jmp("done")
    label("done")
    jmp("done")

CASES.append((13, p13, 0, 28, 24, [2147483649, 0], {'rx': [0], 'tx_left': 2, 'isr': 0, 'x': 28, 'y': 24, 'osr': 0}, 'autopush 0 at 16, autopull 0 at 1, in shifts right, out shifts right|    in y, 31 [3]|    out isr, 8 [1]|    push noblock|    jmp l7|    mov isr, isr|    mov y, x [1]|    wait 0 pin 0|l7:|    jmp !osre done|    jmp done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p14():
    push(iffull)[3]
    wait(1, gpio, 15)
    out(y, 28)
    pull(noblock)
    in_(pins, 1)
    jmp(not_y, "l7")
    jmp(not_x, "done")[3]
    label("l7")
    in_(y, 3)[3]
    label("done")
    jmp("done")

CASES.append((14, p14, 1, 1, 17, [], {'rx': [], 'tx_left': 0, 'isr': 268435456, 'x': 1, 'y': 0, 'osr': 1}, 'autopush 0 at 16, autopull 0 at 1, in shifts right, out shifts right|    push iffull block [3]|    wait 1 gpio 15|    out y, 28|    pull noblock|    in pins, 1|    jmp !y l7|    jmp !x done [3]|l7:|    in y, 3 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=True, pull_thresh=5, in_shiftdir=0, out_shiftdir=0)
def p15():
    in_(null, 32)
    in_(x, 17)[1]
    mov(isr, isr)
    out(y, 8)[3]
    label("done")
    jmp("done")

CASES.append((15, p15, 0, 18, 10, [4107260726, 4294967295, 2147483649], {'rx': [0, 18], 'tx_left': 1, 'isr': 0, 'x': 18, 'y': 244, 'osr': 4294967295}, 'autopush 1 at 5, autopull 1 at 5, in shifts left, out shifts left|    in null, 32|    in x, 17 [1]|    mov isr, isr|    out y, 8 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=5, in_shiftdir=0, out_shiftdir=1)
def p16():
    jmp(x_not_y, "l2")[3]
    jmp(y_dec, "done")
    label("l2")
    out(null, 8)
    mov(x, y)
    mov(isr, invert(osr))
    out(null, 16)
    label("done")
    jmp("done")

CASES.append((16, p16, 0, 21, 23, [0, 0, 578021944], {'rx': [], 'tx_left': 3, 'isr': 4294967295, 'x': 23, 'y': 23, 'osr': 0}, 'autopush 0 at 16, autopull 0 at 5, in shifts left, out shifts right|    jmp x!=y l2 [3]|    jmp y-- done|l2:|    out null, 8|    mov x, y|    mov isr, ~osr|    out null, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=True, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p17():
    push(noblock)
    wait(0, gpio, 15)
    in_(null, 4)
    set(y, 6)
    in_(isr, 6)
    mov(y, isr)
    push()
    in_(x, 32)
    out(null, 16)
    mov(isr, reverse(y))
    mov(osr, reverse(x))[1]
    push(noblock)[1]
    jmp(pin, "done")
    label("done")
    jmp("done")

CASES.append((17, p17, 1, 20, 18, [1285716801], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 20, 'y': 18, 'osr': 1285716801}, 'autopush 0 at 1, autopull 1 at 1, in shifts right, out shifts right|    push noblock|    wait 0 gpio 15|    in null, 4|    set y, 6|    in isr, 6|    mov y, isr|    push block|    in x, 32|    out null, 16|    mov isr, ::y|    mov osr, ::x [1]|    push noblock [1]|    jmp pin done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p18():
    set(y, 19)[1]
    in_(isr, 31)
    out(y, 17)
    set(x, 23)[1]
    out(x, 1)
    out(isr, 8)[1]
    mov(osr, reverse(x))[1]
    in_(null, 1)
    mov(isr, osr)
    set(y, 16)[3]
    in_(null, 16)
    label("done")
    jmp("done")

CASES.append((18, p18, 0, 6, 16, [2147483649, 2147483649, 0], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 0, 'y': 16, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 32, in shifts right, out shifts right|    set y, 19 [1]|    in isr, 31|    out y, 17|    set x, 23 [1]|    out x, 1|    out isr, 8 [1]|    mov osr, ::x [1]|    in null, 1|    mov isr, osr|    set y, 16 [3]|    in null, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p19():
    out(y, 1)[1]
    push(noblock)[3]
    out(x, 7)[3]
    pull(noblock)
    pull(ifempty, noblock)
    label("done")
    jmp("done")

CASES.append((19, p19, 1, 25, 7, [0], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 31, autopull 0 at 16, in shifts right, out shifts right|    out y, 1 [1]|    push noblock [3]|    out x, 7 [3]|    pull noblock|    pull ifempty noblock|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_00: %d programs, %d different" % (len(CASES), different))
