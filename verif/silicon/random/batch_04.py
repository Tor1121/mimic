# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_04.py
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


@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=1)
def p80():
    mov(x, invert(null))[3]
    push(iffull, noblock)
    mov(isr, x)
    set(y, 20)
    mov(osr, null)
    mov(isr, osr)[3]
    push(noblock)
    label("done")
    jmp("done")

CASES.append((80, p80, 1, 12, 0, [2147483649, 456154946, 2147483649, 4294967295], {'rx': [0], 'tx_left': 4, 'isr': 0, 'x': 4294967295, 'y': 20, 'osr': 0}, 'autopush 1 at 8, autopull 0 at 5, in shifts right, out shifts right|    mov x, ~null [3]|    push iffull noblock|    mov isr, x|    set y, 20|    mov osr, null|    mov isr, osr [3]|    push noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=5, in_shiftdir=1, out_shiftdir=0)
def p81():
    push(iffull)[3]
    in_(pins, 1)
    mov(osr, null)
    jmp(x_dec, "l4")[3]
    label("l4")
    push()
    label("done")
    jmp("done")

CASES.append((81, p81, 1, 23, 30, [4294967295, 0, 2779096485, 0], {'rx': [2147483648], 'tx_left': 3, 'isr': 0, 'x': 22, 'y': 30, 'osr': 0}, 'autopush 0 at 16, autopull 1 at 5, in shifts right, out shifts left|    push iffull block [3]|    in pins, 1|    mov osr, null|    jmp x-- l4 [3]|l4:|    push block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p82():
    wait(0, pin, 0)
    pull(ifempty, noblock)
    pull(noblock)
    mov(osr, reverse(osr))[1]
    out(isr, 8)[1]
    label("done")
    jmp("done")

CASES.append((82, p82, 0, 28, 13, [4294967295], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 28, 'y': 13, 'osr': 3670016}, 'autopush 0 at 16, autopull 0 at 32, in shifts left, out shifts right|    wait 0 pin 0|    pull ifempty noblock|    pull noblock|    mov osr, ::osr [1]|    out isr, 8 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p83():
    set(x, 22)
    pull(ifempty, noblock)[3]
    mov(osr, invert(y))[3]
    push()[3]
    out(x, 1)
    label("done")
    jmp("done")

CASES.append((83, p83, 1, 3, 13, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 13, 'osr': 2147483641}, 'autopush 0 at 31, autopull 0 at 32, in shifts left, out shifts right|    set x, 22|    pull ifempty noblock [3]|    mov osr, ~y [3]|    push block [3]|    out x, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p84():
    mov(y, isr)
    in_(null, 29)
    out(x, 1)
    wait(0, gpio, 15)
    mov(y, reverse(x))
    pull()
    mov(osr, x)
    wait(0, pin, 0)
    mov(isr, y)
    label("done")
    jmp("done")

CASES.append((84, p84, 1, 6, 0, [4294967295, 4294967295, 0, 4294967295], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 1, 'y': 0, 'osr': 2147483647}, 'autopush 1 at 32, autopull 1 at 31, in shifts left, out shifts right|    mov y, isr|    in null, 29|    out x, 1|    wait 0 gpio 15|    mov y, ::x|    pull block|    mov osr, x|    wait 0 pin 0|    mov isr, y|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=0)
def p85():
    wait(0, gpio, 15)
    in_(y, 8)
    in_(isr, 8)[3]
    jmp(not_y, "l5")[1]
    push(iffull, noblock)[1]
    label("l5")
    out(x, 19)[1]
    label("done")
    jmp("done")

CASES.append((85, p85, 0, 27, 12, [4294967295, 2049692468, 4294967295], {'rx': [3084], 'tx_left': 3, 'isr': 0, 'x': 0, 'y': 12, 'osr': 0}, 'autopush 0 at 5, autopull 0 at 1, in shifts left, out shifts left|    wait 0 gpio 15|    in y, 8|    in isr, 8 [3]|    jmp !y l5 [1]|    push iffull noblock [1]|l5:|    out x, 19 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p86():
    mov(isr, x)
    out(isr, 16)[1]
    mov(osr, invert(x))
    set(y, 8)[3]
    mov(x, reverse(y))
    jmp("done")
    in_(null, 8)
    pull(noblock)
    label("done")
    jmp("done")

CASES.append((86, p86, 0, 22, 9, [2779096485], {'rx': [], 'tx_left': 0, 'isr': 42405, 'x': 268435456, 'y': 8, 'osr': 4294967273}, 'autopush 0 at 32, autopull 1 at 31, in shifts left, out shifts right|    mov isr, x|    out isr, 16 [1]|    mov osr, ~x|    set y, 8 [3]|    mov x, ::y|    jmp done|    in null, 8|    pull noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p87():
    out(x, 32)
    jmp(not_y, "l4")
    out(isr, 32)
    set(x, 2)[3]
    label("l4")
    out(null, 19)
    mov(isr, invert(x))
    out(null, 4)[3]
    out(x, 8)[1]
    pull(noblock)[3]
    in_(isr, 16)
    in_(x, 31)
    out(null, 1)
    label("done")
    jmp("done")

CASES.append((87, p87, 0, 9, 19, [2779096485], {'rx': [], 'tx_left': 0, 'isr': 1, 'x': 0, 'y': 19, 'osr': 1263225674}, 'autopush 0 at 5, autopull 0 at 31, in shifts right, out shifts left|    out x, 32|    jmp !y l4|    out isr, 32|    set x, 2 [3]|l4:|    out null, 19|    mov isr, ~x|    out null, 4 [3]|    out x, 8 [1]|    pull noblock [3]|    in isr, 16|    in x, 31|    out null, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p88():
    out(isr, 16)
    pull()
    pull(noblock)
    mov(x, invert(null))
    set(x, 8)[3]
    jmp(x_not_y, "done")
    wait(1, gpio, 15)
    set(y, 4)[1]
    in_(osr, 10)[1]
    out(null, 16)[3]
    jmp(x_dec, "done")
    label("done")
    jmp("done")

CASES.append((88, p88, 0, 8, 27, [2555464725], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 8, 'y': 27, 'osr': 8}, 'autopush 1 at 8, autopull 0 at 16, in shifts left, out shifts left|    out isr, 16|    pull block|    pull noblock|    mov x, ~null|    set x, 8 [3]|    jmp x!=y done|    wait 1 gpio 15|    set y, 4 [1]|    in osr, 10 [1]|    out null, 16 [3]|    jmp x-- done|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=5, in_shiftdir=0, out_shiftdir=1)
def p89():
    pull()
    in_(y, 16)[1]
    out(null, 4)
    label("done")
    jmp("done")

CASES.append((89, p89, 0, 28, 9, [2735881180, 1086027411, 0], {'rx': [9], 'tx_left': 2, 'isr': 0, 'x': 28, 'y': 9, 'osr': 170992573}, 'autopush 1 at 8, autopull 0 at 5, in shifts left, out shifts right|    pull block|    in y, 16 [1]|    out null, 4|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=8, in_shiftdir=1, out_shiftdir=1)
def p90():
    wait(0, pin, 0)
    pull(noblock)
    mov(osr, invert(null))
    push()
    mov(osr, reverse(isr))
    out(isr, 8)
    in_(null, 1)
    wait(1, gpio, 15)[1]
    mov(x, isr)
    push(iffull)[1]
    jmp("done")
    out(null, 8)[1]
    in_(null, 21)
    label("done")
    jmp("done")

CASES.append((90, p90, 0, 16, 1, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 16, 'y': 1, 'osr': 0}, 'autopush 0 at 1, autopull 0 at 8, in shifts right, out shifts right|    wait 0 pin 0|    pull noblock|    mov osr, ~null|    push block|    mov osr, ::isr|    out isr, 8|    in null, 1|    wait 1 gpio 15 [1]|    mov x, isr|    push iffull block [1]|    jmp done|    out null, 8 [1]|    in null, 21|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=5, in_shiftdir=0, out_shiftdir=1)
def p91():
    out(isr, 32)
    in_(null, 1)[1]
    mov(isr, isr)
    jmp(not_x, "l5")[1]
    mov(isr, invert(y))
    label("l5")
    push(iffull)
    pull()[1]
    label("done")
    jmp("done")

CASES.append((91, p91, 1, 9, 12, [4294967295, 0, 446550925], {'rx': [], 'tx_left': 1, 'isr': 4294967283, 'x': 9, 'y': 12, 'osr': 0}, 'autopush 0 at 16, autopull 1 at 5, in shifts left, out shifts right|    out isr, 32|    in null, 1 [1]|    mov isr, isr|    jmp !x l5 [1]|    mov isr, ~y|l5:|    push iffull block|    pull block [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=0)
def p92():
    out(null, 32)
    out(null, 8)[3]
    mov(y, reverse(x))
    mov(osr, isr)[3]
    label("done")
    jmp("done")

CASES.append((92, p92, 0, 5, 21, [0], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 5, 'y': 2684354560, 'osr': 0}, 'autopush 0 at 5, autopull 0 at 1, in shifts left, out shifts left|    out null, 32|    out null, 8 [3]|    mov y, ::x|    mov osr, isr [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=0)
def p93():
    in_(osr, 1)[1]
    mov(osr, invert(isr))[1]
    out(y, 32)[1]
    out(x, 8)
    label("done")
    jmp("done")

CASES.append((93, p93, 1, 2, 10, [0, 4294967295], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 0, 'y': 4294967295, 'osr': 0}, 'autopush 0 at 1, autopull 0 at 1, in shifts right, out shifts left|    in osr, 1 [1]|    mov osr, ~isr [1]|    out y, 32 [1]|    out x, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=5, in_shiftdir=0, out_shiftdir=0)
def p94():
    out(isr, 8)[1]
    jmp(x_dec, "l5")[3]
    out(isr, 4)
    push(noblock)[3]
    wait(0, gpio, 15)
    label("l5")
    set(x, 31)[3]
    set(y, 30)[1]
    out(isr, 16)[1]
    mov(isr, osr)
    label("done")
    jmp("done")

CASES.append((94, p94, 0, 27, 16, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 31, 'y': 30, 'osr': 0}, 'autopush 0 at 31, autopull 0 at 5, in shifts left, out shifts left|    out isr, 8 [1]|    jmp x-- l5 [3]|    out isr, 4|    push noblock [3]|    wait 0 gpio 15|l5:|    set x, 31 [3]|    set y, 30 [1]|    out isr, 16 [1]|    mov isr, osr|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p95():
    mov(isr, invert(x))
    pull()[3]
    out(isr, 1)[1]
    mov(y, x)
    jmp(x_dec, "done")
    label("done")
    jmp("done")

CASES.append((95, p95, 1, 11, 14, [1974297755], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 10, 'y': 11, 'osr': 3948595510}, 'autopush 0 at 32, autopull 0 at 32, in shifts left, out shifts left|    mov isr, ~x|    pull block [3]|    out isr, 1 [1]|    mov y, x|    jmp x-- done|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p96():
    out(isr, 4)
    in_(x, 3)
    in_(y, 16)[3]
    label("done")
    jmp("done")

CASES.append((96, p96, 1, 22, 14, [4294967295, 2147483649], {'rx': [6, 14], 'tx_left': 2, 'isr': 0, 'x': 22, 'y': 14, 'osr': 0}, 'autopush 1 at 1, autopull 0 at 32, in shifts left, out shifts left|    out isr, 4|    in x, 3|    in y, 16 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p97():
    set(y, 8)
    set(x, 21)
    in_(pins, 1)
    label("done")
    jmp("done")

CASES.append((97, p97, 1, 18, 14, [915359241], {'rx': [], 'tx_left': 1, 'isr': 1, 'x': 21, 'y': 8, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 32, in shifts left, out shifts left|    set y, 8|    set x, 21|    in pins, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p98():
    mov(y, y)
    out(y, 8)
    out(null, 32)
    set(x, 15)
    out(isr, 32)
    set(y, 9)
    push(iffull)
    mov(y, null)
    jmp("l10")
    jmp(y_dec, "done")[3]
    label("l10")
    mov(osr, invert(osr))
    label("done")
    jmp("done")

CASES.append((98, p98, 0, 29, 24, [1508884029], {'rx': [0], 'tx_left': 1, 'isr': 0, 'x': 15, 'y': 0, 'osr': 4294967295}, 'autopush 0 at 1, autopull 0 at 32, in shifts left, out shifts right|    mov y, y|    out y, 8|    out null, 32|    set x, 15|    out isr, 32|    set y, 9|    push iffull block|    mov y, null|    jmp l10|    jmp y-- done [3]|l10:|    mov osr, ~osr|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p99():
    jmp(not_y, "l2")
    jmp(y_dec, "done")
    label("l2")
    jmp(x_not_y, "l6")[3]
    in_(osr, 20)
    mov(osr, isr)
    mov(x, reverse(x))[1]
    label("l6")
    wait(0, pin, 0)
    push(noblock)[1]
    mov(x, null)[1]
    out(isr, 32)
    label("done")
    jmp("done")

CASES.append((99, p99, 1, 17, 20, [2779096485], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 17, 'y': 19, 'osr': 0}, 'autopush 1 at 1, autopull 0 at 32, in shifts left, out shifts right|    jmp !y l2|    jmp y-- done|l2:|    jmp x!=y l6 [3]|    in osr, 20|    mov osr, isr|    mov x, ::x [1]|l6:|    wait 0 pin 0|    push noblock [1]|    mov x, null [1]|    out isr, 32|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_04: %d programs, %d different" % (len(CASES), different))
