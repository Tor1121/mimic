# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_07.py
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


@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=5, in_shiftdir=1, out_shiftdir=1)
def p140():
    in_(osr, 16)
    mov(x, null)
    out(y, 8)
    mov(y, reverse(null))[3]
    jmp(y_dec, "l5")[1]
    label("l5")
    out(y, 32)
    label("done")
    jmp("done")

CASES.append((140, p140, 1, 21, 24, [4294967295], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 8, autopull 0 at 5, in shifts right, out shifts right|    in osr, 16|    mov x, null|    out y, 8|    mov y, ::null [3]|    jmp y-- l5 [1]|l5:|    out y, 32|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=1)
def p141():
    mov(y, invert(osr))
    pull(noblock)
    pull(ifempty, noblock)
    out(y, 32)
    mov(y, reverse(null))[3]
    out(isr, 4)[3]
    in_(isr, 1)
    in_(y, 3)[1]
    jmp(y_dec, "l9")
    label("l9")
    jmp(not_x, "done")
    label("done")
    jmp("done")

CASES.append((141, p141, 0, 13, 10, [2147483649, 3984449009, 4294967295], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 13, 'y': 4294967295, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 8, in shifts left, out shifts right|    mov y, ~osr|    pull noblock|    pull ifempty noblock|    out y, 32|    mov y, ::null [3]|    out isr, 4 [3]|    in isr, 1|    in y, 3 [1]|    jmp y-- l9|l9:|    jmp !x done|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p142():
    jmp(pin, "l5")
    in_(x, 8)[3]
    pull()[1]
    mov(y, x)
    out(x, 16)[3]
    label("l5")
    out(x, 32)[1]
    label("done")
    jmp("done")

CASES.append((142, p142, 0, 18, 26, [], {'rx': [], 'tx_left': 0, 'isr': 301989888, 'x': 18, 'y': 26, 'osr': 0}, 'autopush 1 at 31, autopull 0 at 31, in shifts right, out shifts right|    jmp pin l5|    in x, 8 [3]|    pull block [1]|    mov y, x|    out x, 16 [3]|l5:|    out x, 32 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=0)
def p143():
    mov(osr, osr)
    jmp(not_y, "l2")
    label("l2")
    out(x, 27)
    out(x, 11)[1]
    label("done")
    jmp("done")

CASES.append((143, p143, 0, 0, 2, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 2, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 31, in shifts left, out shifts left|    mov osr, osr|    jmp !y l2|l2:|    out x, 27|    out x, 11 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p144():
    pull(ifempty, noblock)[1]
    pull()
    mov(x, y)
    jmp(not_y, "l6")
    out(null, 4)
    wait(0, pin, 0)
    label("l6")
    in_(isr, 12)
    mov(x, invert(x))[3]
    mov(osr, reverse(y))[3]
    mov(isr, invert(osr))[3]
    push(noblock)
    label("done")
    jmp("done")

CASES.append((144, p144, 1, 27, 7, [2779096485], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 27, 'y': 7, 'osr': 2779096485}, 'autopush 0 at 31, autopull 0 at 31, in shifts left, out shifts right|    pull ifempty noblock [1]|    pull block|    mov x, y|    jmp !y l6|    out null, 4|    wait 0 pin 0|l6:|    in isr, 12|    mov x, ~x [3]|    mov osr, ::y [3]|    mov isr, ~osr [3]|    push noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p145():
    in_(null, 8)
    push(noblock)[3]
    set(y, 26)
    label("done")
    jmp("done")

CASES.append((145, p145, 1, 17, 7, [2779096485, 2779096485, 4294967295, 484809755], {'rx': [0], 'tx_left': 4, 'isr': 0, 'x': 17, 'y': 26, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 16, in shifts right, out shifts right|    in null, 8|    push noblock [3]|    set y, 26|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p146():
    out(isr, 16)
    push()
    out(isr, 16)
    jmp(pin, "l4")
    label("l4")
    set(y, 19)[3]
    push(noblock)
    pull(noblock)
    push(iffull)
    label("done")
    jmp("done")

CASES.append((146, p146, 1, 20, 10, [2779096485, 4294967295, 1741681443], {'rx': [42405, 42405], 'tx_left': 1, 'isr': 0, 'x': 20, 'y': 19, 'osr': 4294967295}, 'autopush 0 at 32, autopull 1 at 32, in shifts right, out shifts right|    out isr, 16|    push block|    out isr, 16|    jmp pin l4|l4:|    set y, 19 [3]|    push noblock|    pull noblock|    push iffull block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p147():
    out(null, 4)
    mov(isr, y)
    jmp(not_y, "l3")
    label("l3")
    mov(osr, isr)
    set(y, 11)
    pull()[3]
    in_(x, 32)
    mov(osr, reverse(x))
    jmp(pin, "l9")
    label("l9")
    jmp(not_x, "l12")
    mov(x, y)
    in_(x, 13)[3]
    label("l12")
    mov(isr, y)[3]
    label("done")
    jmp("done")

CASES.append((147, p147, 1, 1, 30, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 1, 'y': 30, 'osr': 0}, 'autopush 0 at 8, autopull 1 at 32, in shifts left, out shifts left|    out null, 4|    mov isr, y|    jmp !y l3|l3:|    mov osr, isr|    set y, 11|    pull block [3]|    in x, 32|    mov osr, ::x|    jmp pin l9|l9:|    jmp !x l12|    mov x, y|    in x, 13 [3]|l12:|    mov isr, y [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p148():
    mov(isr, invert(isr))
    pull(ifempty, noblock)
    mov(y, isr)
    set(y, 0)[3]
    label("done")
    jmp("done")

CASES.append((148, p148, 0, 0, 31, [2779096485], {'rx': [], 'tx_left': 0, 'isr': 4294967295, 'x': 0, 'y': 0, 'osr': 2779096485}, 'autopush 1 at 8, autopull 1 at 32, in shifts right, out shifts right|    mov isr, ~isr|    pull ifempty noblock|    mov y, isr|    set y, 0 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=8, in_shiftdir=0, out_shiftdir=1)
def p149():
    pull(noblock)
    push()
    in_(null, 32)
    pull(ifempty, noblock)[1]
    in_(null, 3)[3]
    push(noblock)
    out(x, 32)[1]
    wait(1, pin, 0)
    jmp(y_dec, "done")
    in_(y, 30)[3]
    wait(1, pin, 0)
    mov(isr, reverse(y))
    label("done")
    jmp("done")

CASES.append((149, p149, 1, 6, 28, [4294967295, 2147483649, 2779096485, 3486496258], {'rx': [0, 0], 'tx_left': 2, 'isr': 0, 'x': 4294967295, 'y': 27, 'osr': 2147483649}, 'autopush 0 at 32, autopull 1 at 8, in shifts left, out shifts right|    pull noblock|    push block|    in null, 32|    pull ifempty noblock [1]|    in null, 3 [3]|    push noblock|    out x, 32 [1]|    wait 1 pin 0|    jmp y-- done|    in y, 30 [3]|    wait 1 pin 0|    mov isr, ::y|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p150():
    out(isr, 32)[3]
    jmp(not_osre, "l3")[1]
    out(isr, 1)[1]
    label("l3")
    in_(osr, 1)
    label("done")
    jmp("done")

CASES.append((150, p150, 0, 28, 11, [0, 2147483649, 2944810600], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 28, 'y': 11, 'osr': 0}, 'autopush 1 at 8, autopull 0 at 32, in shifts left, out shifts left|    out isr, 32 [3]|    jmp !osre l3 [1]|    out isr, 1 [1]|l3:|    in osr, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p151():
    out(y, 8)[1]
    mov(osr, osr)[3]
    push(iffull, noblock)[3]
    mov(isr, isr)
    in_(osr, 3)[3]
    pull()
    jmp(not_x, "l9")[1]
    pull()
    in_(x, 14)[3]
    label("l9")
    push(noblock)
    label("done")
    jmp("done")

CASES.append((151, p151, 1, 7, 15, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 7, 'y': 0, 'osr': 0}, 'autopush 1 at 32, autopull 0 at 32, in shifts left, out shifts right|    out y, 8 [1]|    mov osr, osr [3]|    push iffull noblock [3]|    mov isr, isr|    in osr, 3 [3]|    pull block|    jmp !x l9 [1]|    pull block|    in x, 14 [3]|l9:|    push noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p152():
    wait(1, gpio, 15)
    mov(y, null)
    mov(x, reverse(y))
    push()
    push(noblock)[3]
    label("done")
    jmp("done")

CASES.append((152, p152, 0, 2, 3, [4294967295, 3046127253, 4294967295], {'rx': [], 'tx_left': 3, 'isr': 0, 'x': 2, 'y': 3, 'osr': 0}, 'autopush 0 at 16, autopull 0 at 32, in shifts right, out shifts left|    wait 1 gpio 15|    mov y, null|    mov x, ::y|    push block|    push noblock [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=0)
def p153():
    jmp(not_osre, "l5")
    in_(null, 1)
    in_(osr, 25)[1]
    set(x, 9)
    pull(noblock)
    label("l5")
    mov(x, invert(null))
    in_(y, 32)
    jmp(not_y, "l10")
    mov(x, null)[3]
    mov(osr, null)[3]
    label("l10")
    pull(ifempty)
    pull(noblock)
    label("done")
    jmp("done")

CASES.append((153, p153, 1, 0, 12, [4294967295, 0, 877496707, 3131048255], {'rx': [], 'tx_left': 2, 'isr': 12, 'x': 0, 'y': 12, 'osr': 0}, 'autopush 0 at 16, autopull 0 at 8, in shifts left, out shifts left|    jmp !osre l5|    in null, 1|    in osr, 25 [1]|    set x, 9|    pull noblock|l5:|    mov x, ~null|    in y, 32|    jmp !y l10|    mov x, null [3]|    mov osr, null [3]|l10:|    pull ifempty block|    pull noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=16, autopull=True, pull_thresh=8, in_shiftdir=1, out_shiftdir=1)
def p154():
    mov(isr, null)
    out(null, 16)
    mov(x, reverse(y))[1]
    in_(y, 3)[1]
    label("done")
    jmp("done")

CASES.append((154, p154, 1, 31, 18, [0, 2779096485, 3565023535], {'rx': [], 'tx_left': 1, 'isr': 1073741824, 'x': 1207959552, 'y': 18, 'osr': 2779096485}, 'autopush 1 at 16, autopull 1 at 8, in shifts right, out shifts right|    mov isr, null|    out null, 16|    mov x, ::y [1]|    in y, 3 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p155():
    push(noblock)[1]
    in_(x, 32)[1]
    mov(x, isr)
    label("done")
    jmp("done")

CASES.append((155, p155, 0, 2, 12, [3929019014, 3331254097], {'rx': [0], 'tx_left': 1, 'isr': 2, 'x': 2, 'y': 12, 'osr': 3929019014}, 'autopush 0 at 8, autopull 1 at 32, in shifts left, out shifts left|    push noblock [1]|    in x, 32 [1]|    mov x, isr|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p156():
    out(null, 32)[3]
    in_(y, 16)[1]
    out(y, 16)[3]
    out(isr, 1)
    mov(y, x)[1]
    mov(x, null)
    pull()[1]
    mov(x, null)
    set(x, 0)
    push(iffull)
    label("done")
    jmp("done")

CASES.append((156, p156, 1, 1, 13, [2954035251], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 1, 'osr': 2954035251}, 'autopush 0 at 31, autopull 0 at 32, in shifts right, out shifts left|    out null, 32 [3]|    in y, 16 [1]|    out y, 16 [3]|    out isr, 1|    mov y, x [1]|    mov x, null|    pull block [1]|    mov x, null|    set x, 0|    push iffull block|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=0)
def p157():
    jmp(x_dec, "l3")[3]
    set(x, 26)
    push()
    label("l3")
    pull(ifempty, noblock)
    label("done")
    jmp("done")

CASES.append((157, p157, 0, 12, 31, [0], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 11, 'y': 31, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 8, in shifts left, out shifts left|    jmp x-- l3 [3]|    set x, 26|    push block|l3:|    pull ifempty noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p158():
    pull()[1]
    in_(osr, 1)
    out(x, 32)
    jmp(not_x, "l5")
    in_(y, 1)
    label("l5")
    in_(x, 31)[3]
    wait(0, pin, 0)[1]
    pull(ifempty, noblock)
    label("done")
    jmp("done")

CASES.append((158, p158, 1, 25, 19, [2147483649, 1825511227, 2779096485], {'rx': [], 'tx_left': 2, 'isr': 3, 'x': 2147483649, 'y': 19, 'osr': 0}, 'autopush 0 at 8, autopull 0 at 32, in shifts right, out shifts left|    pull block [1]|    in osr, 1|    out x, 32|    jmp !x l5|    in y, 1|l5:|    in x, 31 [3]|    wait 0 pin 0 [1]|    pull ifempty noblock|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=1)
def p159():
    out(y, 4)
    mov(y, x)
    out(x, 8)[3]
    mov(y, isr)
    out(x, 31)
    out(y, 4)[3]
    in_(y, 13)[3]
    mov(x, invert(isr))
    push()
    set(x, 12)[1]
    mov(y, isr)
    label("done")
    jmp("done")

CASES.append((159, p159, 0, 31, 17, [2147483649, 4294967295, 0], {'rx': [0], 'tx_left': 3, 'isr': 0, 'x': 12, 'y': 0, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 31, in shifts right, out shifts right|    out y, 4|    mov y, x|    out x, 8 [3]|    mov y, isr|    out x, 31|    out y, 4 [3]|    in y, 13 [3]|    mov x, ~isr|    push block|    set x, 12 [1]|    mov y, isr|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_07: %d programs, %d different" % (len(CASES), different))
