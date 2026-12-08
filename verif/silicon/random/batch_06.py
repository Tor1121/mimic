# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_06.py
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


@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=0)
def p120():
    jmp(not_osre, "l1")
    label("l1")
    out(isr, 4)
    pull()
    label("done")
    jmp("done")

CASES.append((120, p120, 1, 15, 6, [3322989604, 2779096485, 1289440539], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 15, 'y': 6, 'osr': 3322989604}, 'autopush 1 at 32, autopull 0 at 31, in shifts left, out shifts left|    jmp !osre l1|l1:|    out isr, 4|    pull block|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p121():
    wait(1, pin, 0)[3]
    in_(pins, 1)[1]
    in_(pins, 1)[1]
    in_(isr, 20)
    in_(osr, 3)[1]
    wait(1, gpio, 15)[1]
    mov(osr, x)[1]
    set(y, 24)
    jmp(x_not_y, "l9")[1]
    label("l9")
    set(y, 30)
    label("done")
    jmp("done")

CASES.append((121, p121, 1, 13, 6, [2147483649, 2147483649, 66864133], {'rx': [1, 1, 0, 0], 'tx_left': 3, 'isr': 0, 'x': 13, 'y': 30, 'osr': 13}, 'autopush 1 at 1, autopull 0 at 32, in shifts left, out shifts right|    wait 1 pin 0 [3]|    in pins, 1 [1]|    in pins, 1 [1]|    in isr, 20|    in osr, 3 [1]|    wait 1 gpio 15 [1]|    mov osr, x [1]|    set y, 24|    jmp x!=y l9 [1]|l9:|    set y, 30|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p122():
    out(null, 1)[1]
    mov(y, y)[3]
    in_(y, 31)
    out(y, 4)
    jmp(y_dec, "l9")
    jmp(x_not_y, "l8")
    out(y, 25)[1]
    in_(null, 16)
    label("l8")
    in_(pins, 1)
    label("l9")
    in_(x, 3)
    label("done")
    jmp("done")

CASES.append((122, p122, 1, 1, 24, [], {'rx': [2147483672], 'tx_left': 0, 'isr': 536870912, 'x': 1, 'y': 4294967295, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 31, in shifts right, out shifts right|    out null, 1 [1]|    mov y, y [3]|    in y, 31|    out y, 4|    jmp y-- l9|    jmp x!=y l8|    out y, 25 [1]|    in null, 16|l8:|    in pins, 1|l9:|    in x, 3|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=True, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p123():
    out(x, 32)[1]
    in_(isr, 31)[3]
    set(y, 26)[1]
    mov(y, isr)
    jmp("l9")
    mov(osr, reverse(y))[3]
    mov(y, invert(x))[3]
    in_(isr, 8)
    push(iffull)
    label("l9")
    mov(y, invert(x))[1]
    out(x, 32)[1]
    mov(osr, invert(null))
    label("done")
    jmp("done")

CASES.append((123, p123, 1, 15, 23, [1536313719], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 1536313719, 'y': 2758653576, 'osr': 0}, 'autopush 0 at 1, autopull 1 at 1, in shifts right, out shifts right|    out x, 32 [1]|    in isr, 31 [3]|    set y, 26 [1]|    mov y, isr|    jmp l9|    mov osr, ::y [3]|    mov y, ~x [3]|    in isr, 8|    push iffull block|l9:|    mov y, ~x [1]|    out x, 32 [1]|    mov osr, ~null|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p124():
    pull(noblock)
    jmp(x_not_y, "done")
    out(x, 1)[3]
    wait(0, gpio, 15)
    label("done")
    jmp("done")

CASES.append((124, p124, 0, 17, 30, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 17, 'y': 30, 'osr': 17}, 'autopush 0 at 5, autopull 0 at 32, in shifts right, out shifts right|    pull noblock|    jmp x!=y done|    out x, 1 [3]|    wait 0 gpio 15|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p125():
    jmp(not_x, "l1")[1]
    label("l1")
    wait(0, pin, 0)
    jmp(y_dec, "l3")
    label("l3")
    push(iffull, noblock)[1]
    pull()
    label("done")
    jmp("done")

CASES.append((125, p125, 0, 10, 1, [0, 3798163960], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 10, 'y': 0, 'osr': 0}, 'autopush 0 at 5, autopull 1 at 32, in shifts right, out shifts right|    jmp !x l1 [1]|l1:|    wait 0 pin 0|    jmp y-- l3|l3:|    push iffull noblock [1]|    pull block|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p126():
    mov(x, y)
    mov(isr, y)[1]
    jmp("l5")[1]
    jmp(x_not_y, "done")[3]
    mov(y, null)
    label("l5")
    mov(y, reverse(y))
    in_(isr, 8)[3]
    in_(isr, 8)
    out(y, 8)[3]
    in_(pins, 1)[3]
    in_(y, 1)
    label("done")
    jmp("done")

CASES.append((126, p126, 0, 11, 16, [2147483649, 2147483649, 2121887440], {'rx': [], 'tx_left': 2, 'isr': 4210753, 'x': 16, 'y': 1, 'osr': 8388608}, 'autopush 1 at 32, autopull 1 at 31, in shifts left, out shifts right|    mov x, y|    mov isr, y [1]|    jmp l5 [1]|    jmp x!=y done [3]|    mov y, null|l5:|    mov y, ::y|    in isr, 8 [3]|    in isr, 8|    out y, 8 [3]|    in pins, 1 [3]|    in y, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p127():
    jmp(pin, "l11")[1]
    jmp(not_x, "l10")
    in_(isr, 14)[1]
    out(isr, 16)[3]
    out(x, 8)
    in_(x, 31)[1]
    out(y, 8)
    set(y, 15)
    mov(isr, invert(null))
    pull(noblock)[1]
    label("l10")
    mov(y, y)[3]
    label("l11")
    push()
    label("done")
    jmp("done")

CASES.append((127, p127, 1, 22, 24, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 22, 'y': 24, 'osr': 0}, 'autopush 0 at 16, autopull 1 at 31, in shifts right, out shifts right|    jmp pin l11 [1]|    jmp !x l10|    in isr, 14 [1]|    out isr, 16 [3]|    out x, 8|    in x, 31 [1]|    out y, 8|    set y, 15|    mov isr, ~null|    pull noblock [1]|l10:|    mov y, y [3]|l11:|    push block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p128():
    jmp(not_y, "l7")
    push(iffull)
    mov(y, invert(y))
    set(y, 7)
    mov(x, reverse(null))
    wait(0, pin, 0)[3]
    in_(y, 3)
    label("l7")
    push(noblock)[3]
    in_(y, 3)[1]
    jmp(y_dec, "done")
    jmp(x_not_y, "done")[1]
    label("done")
    jmp("done")

CASES.append((128, p128, 1, 7, 11, [0, 4294967295, 2779096485, 4294967295], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 0, 'y': 7, 'osr': 0}, 'autopush 0 at 16, autopull 1 at 32, in shifts right, out shifts right|    jmp !y l7|    push iffull block|    mov y, ~y|    set y, 7|    mov x, ::null|    wait 0 pin 0 [3]|    in y, 3|l7:|    push noblock [3]|    in y, 3 [1]|    jmp y-- done|    jmp x!=y done [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p129():
    mov(isr, null)
    pull(noblock)[3]
    mov(x, reverse(y))
    mov(y, osr)
    mov(x, reverse(null))
    set(x, 15)
    mov(x, y)
    label("done")
    jmp("done")

CASES.append((129, p129, 0, 26, 31, [3488258292], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 3488258292, 'y': 3488258292, 'osr': 3488258292}, 'autopush 0 at 5, autopull 0 at 32, in shifts left, out shifts left|    mov isr, null|    pull noblock [3]|    mov x, ::y|    mov y, osr|    mov x, ::null|    set x, 15|    mov x, y|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=0)
def p130():
    out(y, 8)[1]
    wait(1, pin, 0)
    jmp(not_osre, "l8")[1]
    out(isr, 23)
    out(null, 32)
    jmp(x_dec, "done")
    out(isr, 4)[3]
    jmp(x_dec, "l11")[1]
    label("l8")
    mov(x, x)[3]
    push(iffull, noblock)[1]
    jmp(x_dec, "l11")[1]
    label("l11")
    in_(pins, 1)[1]
    mov(x, y)
    label("done")
    jmp("done")

CASES.append((130, p130, 0, 8, 0, [183442962, 2779096485], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 8, 'y': 0, 'osr': 0}, 'autopush 1 at 16, autopull 0 at 8, in shifts left, out shifts left|    out y, 8 [1]|    wait 1 pin 0|    jmp !osre l8 [1]|    out isr, 23|    out null, 32|    jmp x-- done|    out isr, 4 [3]|    jmp x-- l11 [1]|l8:|    mov x, x [3]|    push iffull noblock [1]|    jmp x-- l11 [1]|l11:|    in pins, 1 [1]|    mov x, y|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p131():
    in_(null, 1)[1]
    wait(1, pin, 0)
    mov(osr, null)
    jmp(x_not_y, "l5")[3]
    jmp("l11")
    label("l5")
    out(x, 16)
    jmp(x_dec, "done")[1]
    jmp(x_dec, "l11")
    jmp(y_dec, "l9")[3]
    label("l9")
    jmp(x_not_y, "l10")[1]
    label("l10")
    out(x, 8)[3]
    label("l11")
    set(x, 31)[1]
    label("done")
    jmp("done")

CASES.append((131, p131, 0, 28, 28, [2147483649, 2147483649, 4294967295, 2530866911], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 28, 'y': 28, 'osr': 2147483649}, 'autopush 1 at 32, autopull 1 at 32, in shifts right, out shifts right|    in null, 1 [1]|    wait 1 pin 0|    mov osr, null|    jmp x!=y l5 [3]|    jmp l11|l5:|    out x, 16|    jmp x-- done [1]|    jmp x-- l11|    jmp y-- l9 [3]|l9:|    jmp x!=y l10 [1]|l10:|    out x, 8 [3]|l11:|    set x, 31 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=5, autopull=True, pull_thresh=8, in_shiftdir=1, out_shiftdir=1)
def p132():
    out(y, 4)[3]
    jmp(not_x, "l4")[1]
    wait(0, pin, 0)
    in_(x, 16)
    label("l4")
    mov(x, y)
    jmp(not_x, "l6")[1]
    label("l6")
    push()[3]
    jmp(y_dec, "l11")[1]
    set(x, 23)[1]
    mov(osr, invert(x))[3]
    mov(x, invert(x))
    label("l11")
    jmp(x_dec, "done")
    pull(noblock)
    label("done")
    jmp("done")

CASES.append((132, p132, 1, 31, 16, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 31, 'y': 16, 'osr': 0}, 'autopush 1 at 5, autopull 1 at 8, in shifts right, out shifts right|    out y, 4 [3]|    jmp !x l4 [1]|    wait 0 pin 0|    in x, 16|l4:|    mov x, y|    jmp !x l6 [1]|l6:|    push block [3]|    jmp y-- l11 [1]|    set x, 23 [1]|    mov osr, ~x [3]|    mov x, ~x|l11:|    jmp x-- done|    pull noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p133():
    wait(1, pin, 0)[1]
    in_(isr, 32)[3]
    out(y, 32)
    jmp(x_dec, "done")
    label("done")
    jmp("done")

CASES.append((133, p133, 1, 1, 16, [3439076077, 0], {'rx': [0], 'tx_left': 2, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 1 at 8, autopull 0 at 31, in shifts left, out shifts right|    wait 1 pin 0 [1]|    in isr, 32 [3]|    out y, 32|    jmp x-- done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=5, in_shiftdir=0, out_shiftdir=0)
def p134():
    mov(x, null)[1]
    pull(ifempty)[3]
    mov(isr, reverse(x))
    out(y, 15)
    set(x, 6)
    pull()
    wait(0, pin, 0)[3]
    in_(pins, 1)[3]
    mov(x, y)
    label("done")
    jmp("done")

CASES.append((134, p134, 1, 18, 10, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 10, 'osr': 0}, 'autopush 0 at 16, autopull 0 at 5, in shifts left, out shifts left|    mov x, null [1]|    pull ifempty block [3]|    mov isr, ::x|    out y, 15|    set x, 6|    pull block|    wait 0 pin 0 [3]|    in pins, 1 [3]|    mov x, y|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=True, pull_thresh=1, in_shiftdir=1, out_shiftdir=0)
def p135():
    mov(y, x)[1]
    wait(1, pin, 0)[3]
    out(null, 32)
    jmp(not_y, "l9")[3]
    in_(x, 31)
    out(null, 4)[3]
    jmp(x_not_y, "l11")
    pull()
    out(null, 16)[1]
    label("l9")
    jmp(y_dec, "l11")
    push(iffull, noblock)
    label("l11")
    push(iffull)
    label("done")
    jmp("done")

CASES.append((135, p135, 0, 22, 2, [1191775226, 4294967295], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 22, 'y': 22, 'osr': 1191775226}, 'autopush 1 at 31, autopull 1 at 1, in shifts right, out shifts left|    mov y, x [1]|    wait 1 pin 0 [3]|    out null, 32|    jmp !y l9 [3]|    in x, 31|    out null, 4 [3]|    jmp x!=y l11|    pull block|    out null, 16 [1]|l9:|    jmp y-- l11|    push iffull noblock|l11:|    push iffull block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p136():
    out(x, 1)[3]
    pull(ifempty)[3]
    out(y, 4)
    label("done")
    jmp("done")

CASES.append((136, p136, 1, 28, 5, [4294967295, 3639843165, 2779096485, 0], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 1, 'y': 15, 'osr': 4294967264}, 'autopush 0 at 8, autopull 1 at 32, in shifts left, out shifts left|    out x, 1 [3]|    pull ifempty block [3]|    out y, 4|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=1)
def p137():
    jmp(y_dec, "l1")
    label("l1")
    set(x, 11)
    push(iffull)[3]
    label("done")
    jmp("done")

CASES.append((137, p137, 0, 21, 8, [793221687, 4294967295], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 11, 'y': 7, 'osr': 0}, 'autopush 0 at 31, autopull 0 at 8, in shifts left, out shifts right|    jmp y-- l1|l1:|    set x, 11|    push iffull block [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=0)
def p138():
    mov(x, null)[3]
    out(y, 1)[3]
    pull(noblock)[3]
    set(x, 31)[3]
    wait(1, pin, 0)[3]
    out(isr, 16)
    label("done")
    jmp("done")

CASES.append((138, p138, 0, 2, 3, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 31, 'y': 0, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 31, in shifts left, out shifts left|    mov x, null [3]|    out y, 1 [3]|    pull noblock [3]|    set x, 31 [3]|    wait 1 pin 0 [3]|    out isr, 16|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=True, pull_thresh=5, in_shiftdir=0, out_shiftdir=1)
def p139():
    mov(osr, reverse(x))
    out(null, 24)
    jmp(pin, "l5")
    out(y, 16)[1]
    mov(y, y)
    label("l5")
    pull(ifempty)[3]
    pull(noblock)
    in_(y, 4)[1]
    set(y, 15)[1]
    jmp(not_x, "l10")
    label("l10")
    jmp(not_y, "done")[1]
    in_(x, 1)[1]
    label("done")
    jmp("done")

CASES.append((139, p139, 1, 22, 1, [1554542862, 2922031074], {'rx': [], 'tx_left': 1, 'isr': 2, 'x': 22, 'y': 15, 'osr': 1554542862}, 'autopush 0 at 1, autopull 1 at 5, in shifts left, out shifts right|    mov osr, ::x|    out null, 24|    jmp pin l5|    out y, 16 [1]|    mov y, y|l5:|    pull ifempty block [3]|    pull noblock|    in y, 4 [1]|    set y, 15 [1]|    jmp !x l10|l10:|    jmp !y done [1]|    in x, 1 [1]|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_06: %d programs, %d different" % (len(CASES), different))
