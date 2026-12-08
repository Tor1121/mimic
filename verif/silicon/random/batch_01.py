# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_01.py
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


@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=8, in_shiftdir=1, out_shiftdir=0)
def p20():
    out(y, 32)
    out(null, 32)[3]
    mov(isr, reverse(x))
    mov(isr, invert(x))[3]
    push(iffull, noblock)
    in_(y, 32)
    out(y, 4)[1]
    push(noblock)[3]
    mov(y, reverse(null))
    out(null, 16)
    out(isr, 8)
    push(iffull, noblock)[1]
    label("done")
    jmp("done")

CASES.append((20, p20, 1, 14, 5, [641795013, 2269810739, 4294967295, 2147483649], {'rx': [641795013], 'tx_left': 0, 'isr': 128, 'x': 14, 'y': 0, 'osr': 256}, 'autopush 0 at 16, autopull 1 at 8, in shifts right, out shifts left|    out y, 32|    out null, 32 [3]|    mov isr, ::x|    mov isr, ~x [3]|    push iffull noblock|    in y, 32|    out y, 4 [1]|    push noblock [3]|    mov y, ::null|    out null, 16|    out isr, 8|    push iffull noblock [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p21():
    push()
    out(null, 8)
    mov(isr, x)
    in_(osr, 8)[3]
    pull()
    jmp(y_dec, "l8")[3]
    jmp(not_x, "l7")
    label("l7")
    in_(x, 31)
    label("l8")
    in_(pins, 1)
    set(y, 15)
    pull(ifempty, noblock)
    set(x, 22)
    push()[3]
    label("done")
    jmp("done")

CASES.append((21, p21, 0, 11, 15, [2147483649, 2424251232, 2779096485, 942283730], {'rx': [0, 0], 'tx_left': 3, 'isr': 0, 'x': 22, 'y': 15, 'osr': 2147483649}, 'autopush 0 at 8, autopull 0 at 5, in shifts right, out shifts left|    push block|    out null, 8|    mov isr, x|    in osr, 8 [3]|    pull block|    jmp y-- l8 [3]|    jmp !x l7|l7:|    in x, 31|l8:|    in pins, 1|    set y, 15|    pull ifempty noblock|    set x, 22|    push block [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p22():
    jmp(y_dec, "l3")[3]
    in_(x, 32)
    mov(x, invert(x))[3]
    label("l3")
    in_(x, 1)[3]
    wait(0, pin, 0)
    in_(y, 3)[1]
    label("done")
    jmp("done")

CASES.append((22, p22, 0, 24, 6, [1742210818, 2779096485, 2950449092], {'rx': [], 'tx_left': 2, 'isr': 5, 'x': 24, 'y': 5, 'osr': 1742210818}, 'autopush 0 at 5, autopull 1 at 32, in shifts left, out shifts right|    jmp y-- l3 [3]|    in x, 32|    mov x, ~x [3]|l3:|    in x, 1 [3]|    wait 0 pin 0|    in y, 3 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p23():
    pull(ifempty)[1]
    push(iffull)
    push(noblock)
    push(noblock)[3]
    in_(isr, 23)[1]
    mov(y, x)[3]
    set(x, 7)
    mov(isr, reverse(null))
    pull(noblock)
    push()
    label("done")
    jmp("done")

CASES.append((23, p23, 1, 21, 7, [4294967295, 2727008460, 2779096485], {'rx': [0, 0, 0, 0], 'tx_left': 1, 'isr': 0, 'x': 7, 'y': 21, 'osr': 2727008460}, 'autopush 1 at 1, autopull 0 at 32, in shifts left, out shifts right|    pull ifempty block [1]|    push iffull block|    push noblock|    push noblock [3]|    in isr, 23 [1]|    mov y, x [3]|    set x, 7|    mov isr, ::null|    pull noblock|    push block|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=1)
def p24():
    out(y, 26)
    jmp(x_not_y, "l7")
    mov(osr, reverse(null))[1]
    pull(noblock)[1]
    out(x, 8)
    wait(1, pin, 0)
    mov(x, isr)[1]
    label("l7")
    pull()
    wait(0, pin, 0)
    out(y, 1)[3]
    mov(osr, y)
    pull(ifempty, noblock)[3]
    label("done")
    jmp("done")

CASES.append((24, p24, 0, 12, 4, [754227938], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 12, 'y': 0, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 5, in shifts right, out shifts right|    out y, 26|    jmp x!=y l7|    mov osr, ::null [1]|    pull noblock [1]|    out x, 8|    wait 1 pin 0|    mov x, isr [1]|l7:|    pull block|    wait 0 pin 0|    out y, 1 [3]|    mov osr, y|    pull ifempty noblock [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=0)
def p25():
    push(iffull)
    push(noblock)
    mov(x, invert(isr))
    pull(ifempty)[3]
    pull(noblock)[1]
    set(y, 10)[1]
    label("done")
    jmp("done")

CASES.append((25, p25, 0, 23, 21, [2147483649, 2779096485, 2779096485], {'rx': [0], 'tx_left': 1, 'isr': 0, 'x': 4294967295, 'y': 10, 'osr': 2779096485}, 'autopush 0 at 5, autopull 0 at 8, in shifts left, out shifts left|    push iffull block|    push noblock|    mov x, ~isr|    pull ifempty block [3]|    pull noblock [1]|    set y, 10 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=0)
def p26():
    out(isr, 4)
    set(x, 12)
    mov(y, reverse(y))[3]
    jmp(not_y, "done")
    jmp("done")
    label("done")
    jmp("done")

CASES.append((26, p26, 0, 4, 15, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 4, 'y': 15, 'osr': 0}, 'autopush 1 at 1, autopull 1 at 16, in shifts right, out shifts left|    out isr, 4|    set x, 12|    mov y, ::y [3]|    jmp !y done|    jmp done|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p27():
    pull(noblock)
    in_(x, 16)[3]
    in_(isr, 3)[1]
    jmp(pin, "l8")[3]
    jmp(x_dec, "l8")
    push(iffull, noblock)
    mov(x, isr)[3]
    in_(x, 1)
    label("l8")
    mov(osr, null)
    label("done")
    jmp("done")

CASES.append((27, p27, 1, 14, 17, [], {'rx': [], 'tx_left': 0, 'isr': 118, 'x': 14, 'y': 17, 'osr': 0}, 'autopush 1 at 31, autopull 1 at 32, in shifts left, out shifts left|    pull noblock|    in x, 16 [3]|    in isr, 3 [1]|    jmp pin l8 [3]|    jmp x-- l8|    push iffull noblock|    mov x, isr [3]|    in x, 1|l8:|    mov osr, null|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p28():
    set(x, 26)
    mov(osr, reverse(null))[1]
    jmp(x_dec, "done")[3]
    label("done")
    jmp("done")

CASES.append((28, p28, 1, 15, 6, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 25, 'y': 6, 'osr': 0}, 'autopush 0 at 16, autopull 0 at 31, in shifts right, out shifts right|    set x, 26|    mov osr, ::null [1]|    jmp x-- done [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=True, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p29():
    out(isr, 4)[3]
    out(isr, 4)
    in_(isr, 8)
    out(y, 8)[1]
    label("done")
    jmp("done")

CASES.append((29, p29, 1, 5, 25, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 5, 'y': 25, 'osr': 0}, 'autopush 0 at 5, autopull 1 at 5, in shifts right, out shifts left|    out isr, 4 [3]|    out isr, 4|    in isr, 8|    out y, 8 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=8, in_shiftdir=1, out_shiftdir=1)
def p30():
    out(null, 1)[3]
    set(y, 1)[1]
    in_(osr, 21)
    push(noblock)
    mov(isr, reverse(isr))[3]
    mov(x, osr)[3]
    jmp(x_not_y, "l9")
    mov(x, invert(osr))
    out(x, 8)[3]
    label("l9")
    mov(x, null)
    in_(isr, 31)
    label("done")
    jmp("done")

CASES.append((30, p30, 0, 16, 25, [1362367774, 2779096485, 2779096485], {'rx': [0], 'tx_left': 3, 'isr': 0, 'x': 0, 'y': 1, 'osr': 0}, 'autopush 0 at 5, autopull 0 at 8, in shifts right, out shifts right|    out null, 1 [3]|    set y, 1 [1]|    in osr, 21|    push noblock|    mov isr, ::isr [3]|    mov x, osr [3]|    jmp x!=y l9|    mov x, ~osr|    out x, 8 [3]|l9:|    mov x, null|    in isr, 31|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p31():
    jmp(x_dec, "l5")[1]
    jmp(y_dec, "l10")
    in_(pins, 1)
    pull(ifempty, noblock)
    mov(x, invert(null))
    label("l5")
    mov(y, isr)
    mov(x, null)[1]
    mov(x, reverse(y))
    in_(isr, 31)[3]
    jmp(y_dec, "done")
    label("l10")
    mov(isr, reverse(null))[3]
    label("done")
    jmp("done")

CASES.append((31, p31, 0, 14, 5, [3975482222, 2147483649], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 0, 'y': 4294967295, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 32, in shifts right, out shifts left|    jmp x-- l5 [1]|    jmp y-- l10|    in pins, 1|    pull ifempty noblock|    mov x, ~null|l5:|    mov y, isr|    mov x, null [1]|    mov x, ::y|    in isr, 31 [3]|    jmp y-- done|l10:|    mov isr, ::null [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=8, in_shiftdir=1, out_shiftdir=0)
def p32():
    out(y, 8)
    out(null, 16)
    in_(x, 32)[3]
    in_(isr, 31)[1]
    in_(null, 1)[3]
    pull()[3]
    in_(pins, 1)[1]
    in_(isr, 32)[3]
    push(noblock)[1]
    push(noblock)[1]
    push(iffull)[3]
    label("done")
    jmp("done")

CASES.append((32, p32, 1, 29, 22, [2147483649, 2779096485], {'rx': [], 'tx_left': 0, 'isr': 29, 'x': 29, 'y': 128, 'osr': 2779054080}, 'autopush 0 at 8, autopull 1 at 8, in shifts right, out shifts left|    out y, 8|    out null, 16|    in x, 32 [3]|    in isr, 31 [1]|    in null, 1 [3]|    pull block [3]|    in pins, 1 [1]|    in isr, 32 [3]|    push noblock [1]|    push noblock [1]|    push iffull block [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=True, pull_thresh=1, in_shiftdir=0, out_shiftdir=0)
def p33():
    out(null, 16)[1]
    jmp("l4")
    in_(isr, 8)[1]
    jmp(x_dec, "l5")[3]
    label("l4")
    mov(x, x)
    label("l5")
    jmp(pin, "done")
    label("done")
    jmp("done")

CASES.append((33, p33, 1, 19, 18, [4120926005, 0], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 19, 'y': 18, 'osr': 0}, 'autopush 0 at 1, autopull 1 at 1, in shifts left, out shifts left|    out null, 16 [1]|    jmp l4|    in isr, 8 [1]|    jmp x-- l5 [3]|l4:|    mov x, x|l5:|    jmp pin done|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=1)
def p34():
    out(x, 16)
    push(noblock)
    pull(noblock)
    mov(isr, null)[1]
    out(y, 8)[1]
    out(isr, 32)
    push(iffull, noblock)
    out(null, 6)[1]
    jmp(not_y, "done")[1]
    label("done")
    jmp("done")

CASES.append((34, p34, 0, 4, 13, [0, 440177509], {'rx': [0, 0], 'tx_left': 1, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 5, autopull 0 at 5, in shifts right, out shifts right|    out x, 16|    push noblock|    pull noblock|    mov isr, null [1]|    out y, 8 [1]|    out isr, 32|    push iffull noblock|    out null, 6 [1]|    jmp !y done [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p35():
    pull(ifempty)
    out(null, 32)
    out(isr, 8)
    label("done")
    jmp("done")

CASES.append((35, p35, 0, 1, 11, [2779096485, 4294967295, 0, 1024741960], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 1, 'y': 11, 'osr': 0}, 'autopush 0 at 1, autopull 0 at 16, in shifts right, out shifts right|    pull ifempty block|    out null, 32|    out isr, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p36():
    in_(x, 20)
    jmp(x_not_y, "l4")
    mov(y, x)
    set(x, 5)[1]
    label("l4")
    in_(x, 1)
    in_(osr, 1)
    set(y, 27)
    pull(noblock)
    in_(null, 25)[1]
    jmp(not_y, "done")
    mov(x, x)[1]
    label("done")
    jmp("done")

CASES.append((36, p36, 1, 1, 23, [2779096485, 2779096485], {'rx': [], 'tx_left': 1, 'isr': 32, 'x': 1, 'y': 27, 'osr': 2779096485}, 'autopush 0 at 16, autopull 0 at 16, in shifts right, out shifts right|    in x, 20|    jmp x!=y l4|    mov y, x|    set x, 5 [1]|l4:|    in x, 1|    in osr, 1|    set y, 27|    pull noblock|    in null, 25 [1]|    jmp !y done|    mov x, x [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=1, in_shiftdir=0, out_shiftdir=0)
def p37():
    jmp(y_dec, "l2")
    out(y, 4)
    label("l2")
    mov(isr, null)
    wait(1, pin, 0)
    out(null, 1)
    label("done")
    jmp("done")

CASES.append((37, p37, 1, 22, 23, [4294967295, 0], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 22, 'y': 22, 'osr': 0}, 'autopush 1 at 32, autopull 1 at 1, in shifts left, out shifts left|    jmp y-- l2|    out y, 4|l2:|    mov isr, null|    wait 1 pin 0|    out null, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p38():
    in_(y, 1)
    mov(isr, invert(isr))
    in_(pins, 1)
    set(x, 12)
    set(x, 23)[3]
    mov(y, y)
    in_(isr, 28)[1]
    push(noblock)
    label("done")
    jmp("done")

CASES.append((38, p38, 0, 1, 10, [0], {'rx': [4294967287], 'tx_left': 0, 'isr': 0, 'x': 23, 'y': 10, 'osr': 0}, 'autopush 0 at 8, autopull 1 at 32, in shifts right, out shifts right|    in y, 1|    mov isr, ~isr|    in pins, 1|    set x, 12|    set x, 23 [3]|    mov y, y|    in isr, 28 [1]|    push noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p39():
    in_(isr, 32)
    jmp(x_not_y, "l5")[3]
    in_(isr, 3)
    mov(x, null)[1]
    out(y, 1)[3]
    label("l5")
    in_(isr, 31)
    mov(x, reverse(null))[1]
    mov(isr, null)
    set(y, 14)
    in_(y, 16)[1]
    label("done")
    jmp("done")

CASES.append((39, p39, 1, 27, 13, [], {'rx': [], 'tx_left': 0, 'isr': 14, 'x': 0, 'y': 14, 'osr': 0}, 'autopush 0 at 8, autopull 1 at 32, in shifts left, out shifts right|    in isr, 32|    jmp x!=y l5 [3]|    in isr, 3|    mov x, null [1]|    out y, 1 [3]|l5:|    in isr, 31|    mov x, ::null [1]|    mov isr, null|    set y, 14|    in y, 16 [1]|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_01: %d programs, %d different" % (len(CASES), different))
