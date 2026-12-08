# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_11.py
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


@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=8, in_shiftdir=1, out_shiftdir=0)
def p220():
    mov(x, y)
    out(x, 1)
    push()
    set(x, 10)
    in_(osr, 3)
    mov(y, x)
    mov(osr, y)
    jmp(x_not_y, "l10")
    jmp(not_osre, "l9")
    label("l9")
    out(x, 4)
    label("l10")
    push(iffull, noblock)[1]
    mov(osr, x)
    out(null, 7)
    label("done")
    jmp("done")

CASES.append((220, p220, 0, 17, 5, [2779096485, 232128329], {'rx': [0], 'tx_left': 2, 'isr': 0, 'x': 0, 'y': 10, 'osr': 0}, 'autopush 1 at 8, autopull 0 at 8, in shifts right, out shifts left|    mov x, y|    out x, 1|    push block|    set x, 10|    in osr, 3|    mov y, x|    mov osr, y|    jmp x!=y l10|    jmp !osre l9|l9:|    out x, 4|l10:|    push iffull noblock [1]|    mov osr, x|    out null, 7|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=8, in_shiftdir=1, out_shiftdir=1)
def p221():
    jmp("l1")
    label("l1")
    mov(osr, invert(y))
    push(noblock)[3]
    in_(null, 31)
    out(isr, 1)
    jmp(not_x, "done")
    out(y, 4)[3]
    jmp("l9")[1]
    in_(null, 1)
    label("l9")
    jmp(x_not_y, "done")
    label("done")
    jmp("done")

CASES.append((221, p221, 0, 6, 25, [0, 2779096485, 823192414], {'rx': [0], 'tx_left': 2, 'isr': 0, 'x': 6, 'y': 3, 'osr': 134217727}, 'autopush 1 at 32, autopull 1 at 8, in shifts right, out shifts right|    jmp l1|l1:|    mov osr, ~y|    push noblock [3]|    in null, 31|    out isr, 1|    jmp !x done|    out y, 4 [3]|    jmp l9 [1]|    in null, 1|l9:|    jmp x!=y done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=5, in_shiftdir=1, out_shiftdir=1)
def p222():
    set(x, 30)[3]
    in_(y, 14)
    mov(x, reverse(y))[1]
    push(noblock)
    out(y, 16)
    out(isr, 16)
    pull()
    jmp(not_y, "done")[3]
    push(iffull, noblock)[1]
    mov(isr, x)[1]
    label("done")
    jmp("done")

CASES.append((222, p222, 1, 5, 15, [], {'rx': [3932160], 'tx_left': 0, 'isr': 0, 'x': 4026531840, 'y': 15, 'osr': 0}, 'autopush 0 at 32, autopull 1 at 5, in shifts right, out shifts right|    set x, 30 [3]|    in y, 14|    mov x, ::y [1]|    push noblock|    out y, 16|    out isr, 16|    pull block|    jmp !y done [3]|    push iffull noblock [1]|    mov isr, x [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p223():
    pull(noblock)[3]
    out(null, 4)
    mov(x, invert(x))[1]
    mov(isr, invert(x))
    in_(null, 3)[3]
    mov(isr, invert(x))
    mov(y, isr)[1]
    pull()
    out(null, 16)[1]
    label("done")
    jmp("done")

CASES.append((223, p223, 0, 13, 0, [2779096485, 0, 2147483649, 3031791841], {'rx': [104], 'tx_left': 2, 'isr': 13, 'x': 4294967282, 'y': 13, 'osr': 0}, 'autopush 1 at 1, autopull 1 at 31, in shifts left, out shifts right|    pull noblock [3]|    out null, 4|    mov x, ~x [1]|    mov isr, ~x|    in null, 3 [3]|    mov isr, ~x|    mov y, isr [1]|    pull block|    out null, 16 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=0)
def p224():
    out(x, 4)
    pull()
    push(noblock)
    out(y, 1)
    push(iffull)
    out(y, 16)[1]
    out(isr, 16)
    mov(isr, y)
    jmp(y_dec, "l11")
    pull()[1]
    jmp(not_x, "l11")
    label("l11")
    set(x, 13)
    wait(0, gpio, 15)[1]
    label("done")
    jmp("done")

CASES.append((224, p224, 1, 0, 5, [0], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 4294967295, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 31, in shifts left, out shifts left|    out x, 4|    pull block|    push noblock|    out y, 1|    push iffull block|    out y, 16 [1]|    out isr, 16|    mov isr, y|    jmp y-- l11|    pull block [1]|    jmp !x l11|l11:|    set x, 13|    wait 0 gpio 15 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=1)
def p225():
    set(y, 25)[1]
    push()
    out(null, 32)
    set(x, 27)
    pull(ifempty, noblock)[1]
    set(y, 18)[3]
    pull(ifempty)
    push()[3]
    mov(osr, y)
    push(iffull, noblock)[1]
    label("done")
    jmp("done")

CASES.append((225, p225, 0, 21, 21, [], {'rx': [0, 0], 'tx_left': 0, 'isr': 0, 'x': 27, 'y': 18, 'osr': 18}, 'autopush 1 at 16, autopull 0 at 1, in shifts left, out shifts right|    set y, 25 [1]|    push block|    out null, 32|    set x, 27|    pull ifempty noblock [1]|    set y, 18 [3]|    pull ifempty block|    push block [3]|    mov osr, y|    push iffull noblock [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=0)
def p226():
    jmp(not_x, "l2")[1]
    push(noblock)[3]
    label("l2")
    jmp(not_y, "l4")
    set(y, 27)
    label("l4")
    jmp("done")[3]
    out(null, 11)
    mov(x, reverse(x))
    label("done")
    jmp("done")

CASES.append((226, p226, 1, 31, 27, [2779096485, 3996388117, 2147483649, 2147483649], {'rx': [0], 'tx_left': 4, 'isr': 0, 'x': 31, 'y': 27, 'osr': 0}, 'autopush 0 at 5, autopull 0 at 1, in shifts right, out shifts left|    jmp !x l2 [1]|    push noblock [3]|l2:|    jmp !y l4|    set y, 27|l4:|    jmp done [3]|    out null, 11|    mov x, ::x|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=True, pull_thresh=8, in_shiftdir=1, out_shiftdir=0)
def p227():
    set(x, 26)
    mov(osr, isr)[1]
    out(isr, 32)[1]
    push(iffull, noblock)
    label("done")
    jmp("done")

CASES.append((227, p227, 1, 10, 22, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 26, 'y': 22, 'osr': 0}, 'autopush 1 at 8, autopull 1 at 8, in shifts right, out shifts left|    set x, 26|    mov osr, isr [1]|    out isr, 32 [1]|    push iffull noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p228():
    out(y, 10)
    out(x, 8)
    out(null, 23)
    out(isr, 32)
    mov(y, y)[3]
    push(iffull)[1]
    label("done")
    jmp("done")

CASES.append((228, p228, 0, 29, 19, [4294967295, 2147483649, 2143409622], {'rx': [0], 'tx_left': 3, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 1 at 5, autopull 0 at 31, in shifts right, out shifts right|    out y, 10|    out x, 8|    out null, 23|    out isr, 32|    mov y, y [3]|    push iffull block [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=1)
def p229():
    in_(x, 16)
    pull()
    in_(null, 1)
    label("done")
    jmp("done")

CASES.append((229, p229, 1, 24, 21, [4294967295, 2147483649, 3110541866], {'rx': [], 'tx_left': 2, 'isr': 48, 'x': 24, 'y': 21, 'osr': 4294967295}, 'autopush 0 at 8, autopull 0 at 8, in shifts left, out shifts right|    in x, 16|    pull block|    in null, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=True, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p230():
    out(isr, 23)[1]
    in_(null, 1)
    pull(ifempty, noblock)
    label("done")
    jmp("done")

CASES.append((230, p230, 1, 13, 9, [2110806046], {'rx': [], 'tx_left': 0, 'isr': 8245336, 'x': 13, 'y': 9, 'osr': 13}, 'autopush 0 at 1, autopull 1 at 16, in shifts left, out shifts left|    out isr, 23 [1]|    in null, 1|    pull ifempty noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p231():
    mov(osr, invert(osr))[1]
    pull(ifempty)
    out(null, 4)
    wait(0, pin, 0)
    pull(noblock)
    mov(osr, osr)[3]
    mov(isr, x)
    jmp(not_osre, "l11")
    in_(x, 11)
    out(isr, 1)
    pull(ifempty, noblock)[1]
    label("l11")
    out(x, 4)[1]
    label("done")
    jmp("done")

CASES.append((231, p231, 0, 9, 19, [1082134543, 1304426284, 2147483649, 3087430861], {'rx': [], 'tx_left': 3, 'isr': 9, 'x': 4, 'y': 19, 'osr': 134283504}, 'autopush 0 at 1, autopull 0 at 32, in shifts right, out shifts left|    mov osr, ~osr [1]|    pull ifempty block|    out null, 4|    wait 0 pin 0|    pull noblock|    mov osr, osr [3]|    mov isr, x|    jmp !osre l11|    in x, 11|    out isr, 1|    pull ifempty noblock [1]|l11:|    out x, 4 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p232():
    mov(x, reverse(isr))[1]
    push(noblock)[1]
    mov(osr, invert(null))
    out(isr, 8)[1]
    mov(isr, osr)[3]
    out(null, 32)
    in_(osr, 1)
    jmp(not_osre, "l10")
    out(null, 16)
    jmp(x_not_y, "l12")
    label("l10")
    mov(osr, y)[1]
    pull()
    label("l12")
    mov(x, reverse(y))[1]
    label("done")
    jmp("done")

CASES.append((232, p232, 0, 13, 6, [], {'rx': [0], 'tx_left': 0, 'isr': 8388607, 'x': 1610612736, 'y': 6, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 32, in shifts right, out shifts right|    mov x, ::isr [1]|    push noblock [1]|    mov osr, ~null|    out isr, 8 [1]|    mov isr, osr [3]|    out null, 32|    in osr, 1|    jmp !osre l10|    out null, 16|    jmp x!=y l12|l10:|    mov osr, y [1]|    pull block|l12:|    mov x, ::y [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p233():
    out(x, 32)
    pull()[3]
    push(iffull, noblock)[1]
    push(noblock)
    jmp(x_dec, "l6")
    set(x, 16)
    label("l6")
    mov(y, isr)
    label("done")
    jmp("done")

CASES.append((233, p233, 1, 9, 13, [1854758445, 1786885380, 4294967295, 367950], {'rx': [0], 'tx_left': 3, 'isr': 0, 'x': 16, 'y': 0, 'osr': 1854758445}, 'autopush 0 at 1, autopull 0 at 32, in shifts left, out shifts right|    out x, 32|    pull block [3]|    push iffull noblock [1]|    push noblock|    jmp x-- l6|    set x, 16|l6:|    mov y, isr|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p234():
    jmp("done")
    in_(pins, 1)[3]
    pull()
    mov(x, invert(x))
    out(y, 4)[3]
    jmp(pin, "l7")
    out(x, 16)[1]
    label("l7")
    wait(1, gpio, 15)
    out(y, 30)
    push()[3]
    in_(y, 8)[1]
    label("done")
    jmp("done")

CASES.append((234, p234, 1, 29, 14, [2147483649, 2779096485], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 29, 'y': 14, 'osr': 2147483649}, 'autopush 0 at 32, autopull 1 at 31, in shifts left, out shifts right|    jmp done|    in pins, 1 [3]|    pull block|    mov x, ~x|    out y, 4 [3]|    jmp pin l7|    out x, 16 [1]|l7:|    wait 1 gpio 15|    out y, 30|    push block [3]|    in y, 8 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=8, in_shiftdir=1, out_shiftdir=0)
def p235():
    push(noblock)
    in_(x, 16)
    set(x, 8)
    push(iffull)
    push()[1]
    set(x, 14)
    push()
    in_(isr, 31)
    mov(osr, isr)[3]
    jmp(not_y, "done")
    label("done")
    jmp("done")

CASES.append((235, p235, 0, 25, 21, [0, 2815357552, 0], {'rx': [0, 1638400, 0, 0], 'tx_left': 2, 'isr': 0, 'x': 14, 'y': 21, 'osr': 0}, 'autopush 0 at 16, autopull 1 at 8, in shifts right, out shifts left|    push noblock|    in x, 16|    set x, 8|    push iffull block|    push block [1]|    set x, 14|    push block|    in isr, 31|    mov osr, isr [3]|    jmp !y done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p236():
    set(y, 3)[3]
    mov(osr, reverse(y))
    push(noblock)
    jmp(x_dec, "l7")
    in_(osr, 1)[1]
    in_(y, 16)
    out(x, 1)
    label("l7")
    jmp(not_y, "l10")
    jmp(not_y, "l9")
    label("l9")
    jmp(not_osre, "done")
    label("l10")
    set(y, 9)
    label("done")
    jmp("done")

CASES.append((236, p236, 0, 29, 10, [2779096485, 3773128142, 0, 1193377886], {'rx': [0], 'tx_left': 4, 'isr': 0, 'x': 28, 'y': 3, 'osr': 3221225472}, 'autopush 0 at 5, autopull 0 at 32, in shifts left, out shifts left|    set y, 3 [3]|    mov osr, ::y|    push noblock|    jmp x-- l7|    in osr, 1 [1]|    in y, 16|    out x, 1|l7:|    jmp !y l10|    jmp !y l9|l9:|    jmp !osre done|l10:|    set y, 9|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=8, in_shiftdir=1, out_shiftdir=1)
def p237():
    jmp(not_x, "done")[3]
    jmp(pin, "l2")[1]
    label("l2")
    jmp(pin, "done")[1]
    mov(isr, invert(null))
    label("done")
    jmp("done")

CASES.append((237, p237, 1, 28, 16, [0], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 28, 'y': 16, 'osr': 0}, 'autopush 0 at 32, autopull 1 at 8, in shifts right, out shifts right|    jmp !x done [3]|    jmp pin l2 [1]|l2:|    jmp pin done [1]|    mov isr, ~null|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p238():
    jmp(not_y, "done")[3]
    push()[1]
    out(y, 19)
    jmp(not_y, "done")
    out(isr, 32)
    label("done")
    jmp("done")

CASES.append((238, p238, 0, 13, 27, [3216270793, 4294967295, 2265559746, 4294967295], {'rx': [0], 'tx_left': 4, 'isr': 0, 'x': 13, 'y': 0, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 32, in shifts left, out shifts right|    jmp !y done [3]|    push block [1]|    out y, 19|    jmp !y done|    out isr, 32|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=1)
def p239():
    jmp(x_not_y, "l4")[1]
    set(y, 11)[3]
    pull(ifempty, noblock)
    wait(0, gpio, 15)[1]
    label("l4")
    out(x, 4)[3]
    wait(1, gpio, 15)
    wait(1, gpio, 15)[3]
    mov(isr, invert(osr))
    mov(y, null)
    wait(1, gpio, 15)
    in_(isr, 31)[3]
    set(x, 18)
    mov(isr, isr)[3]
    label("done")
    jmp("done")

CASES.append((239, p239, 1, 6, 14, [3271433084, 2147483649, 2779096485], {'rx': [], 'tx_left': 3, 'isr': 4294967295, 'x': 18, 'y': 0, 'osr': 0}, 'autopush 0 at 5, autopull 0 at 1, in shifts left, out shifts right|    jmp x!=y l4 [1]|    set y, 11 [3]|    pull ifempty noblock|    wait 0 gpio 15 [1]|l4:|    out x, 4 [3]|    wait 1 gpio 15|    wait 1 gpio 15 [3]|    mov isr, ~osr|    mov y, null|    wait 1 gpio 15|    in isr, 31 [3]|    set x, 18|    mov isr, isr [3]|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_11: %d programs, %d different" % (len(CASES), different))
