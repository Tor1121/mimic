# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/batch_02.py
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


@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=0)
def p40():
    push(noblock)
    in_(y, 16)
    out(y, 16)
    mov(y, y)
    mov(x, reverse(osr))[1]
    pull(noblock)[3]
    pull()[3]
    label("done")
    jmp("done")

CASES.append((40, p40, 1, 5, 28, [710379200, 221545565, 2779096485], {'rx': [0], 'tx_left': 1, 'isr': 28, 'x': 0, 'y': 0, 'osr': 221545565}, 'autopush 0 at 16, autopull 0 at 32, in shifts left, out shifts left|    push noblock|    in y, 16|    out y, 16|    mov y, y|    mov x, ::osr [1]|    pull noblock [3]|    pull block [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=32, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=0)
def p41():
    set(x, 23)[3]
    in_(x, 16)
    push(noblock)[1]
    pull(noblock)[1]
    jmp(x_dec, "l6")
    in_(x, 3)[3]
    label("l6")
    pull(noblock)
    wait(1, gpio, 15)
    label("done")
    jmp("done")

CASES.append((41, p41, 0, 28, 28, [2779096485], {'rx': [1507328], 'tx_left': 0, 'isr': 0, 'x': 22, 'y': 28, 'osr': 2779096485}, 'autopush 1 at 32, autopull 1 at 16, in shifts right, out shifts left|    set x, 23 [3]|    in x, 16|    push noblock [1]|    pull noblock [1]|    jmp x-- l6|    in x, 3 [3]|l6:|    pull noblock|    wait 1 gpio 15|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=False, pull_thresh=1, in_shiftdir=0, out_shiftdir=1)
def p42():
    jmp(not_x, "l2")[3]
    out(isr, 4)[1]
    label("l2")
    out(x, 32)[1]
    out(null, 4)[3]
    in_(pins, 1)[3]
    jmp(not_x, "l10")
    out(null, 8)
    out(isr, 16)[1]
    in_(pins, 1)
    out(isr, 32)
    label("l10")
    in_(y, 31)
    label("done")
    jmp("done")

CASES.append((42, p42, 0, 27, 3, [4294967295], {'rx': [], 'tx_left': 1, 'isr': 3, 'x': 0, 'y': 3, 'osr': 0}, 'autopush 0 at 16, autopull 0 at 1, in shifts left, out shifts right|    jmp !x l2 [3]|    out isr, 4 [1]|l2:|    out x, 32 [1]|    out null, 4 [3]|    in pins, 1 [3]|    jmp !x l10|    out null, 8|    out isr, 16 [1]|    in pins, 1|    out isr, 32|l10:|    in y, 31|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=31, autopull=False, pull_thresh=16, in_shiftdir=1, out_shiftdir=0)
def p43():
    in_(y, 1)[1]
    out(isr, 20)
    push(noblock)
    wait(1, gpio, 15)[1]
    wait(0, gpio, 15)[3]
    in_(null, 32)[3]
    in_(isr, 8)[1]
    pull(noblock)
    in_(x, 1)
    mov(x, invert(isr))
    label("done")
    jmp("done")

CASES.append((43, p43, 1, 14, 20, [1544123057, 3783414573], {'rx': [0], 'tx_left': 2, 'isr': 0, 'x': 14, 'y': 20, 'osr': 0}, 'autopush 1 at 31, autopull 0 at 16, in shifts right, out shifts left|    in y, 1 [1]|    out isr, 20|    push noblock|    wait 1 gpio 15 [1]|    wait 0 gpio 15 [3]|    in null, 32 [3]|    in isr, 8 [1]|    pull noblock|    in x, 1|    mov x, ~isr|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=1, in_shiftdir=1, out_shiftdir=1)
def p44():
    mov(x, reverse(null))[3]
    mov(y, x)[3]
    in_(x, 1)[1]
    jmp(x_not_y, "l4")[1]
    label("l4")
    set(x, 11)
    wait(1, pin, 0)[3]
    mov(isr, y)
    wait(0, gpio, 15)
    out(y, 4)
    label("done")
    jmp("done")

CASES.append((44, p44, 0, 8, 30, [3146532557, 2924775271, 2779096485, 4294967295], {'rx': [], 'tx_left': 4, 'isr': 0, 'x': 11, 'y': 0, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 1, in shifts right, out shifts right|    mov x, ::null [3]|    mov y, x [3]|    in x, 1 [1]|    jmp x!=y l4 [1]|l4:|    set x, 11|    wait 1 pin 0 [3]|    mov isr, y|    wait 0 gpio 15|    out y, 4|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=0)
def p45():
    pull(ifempty, noblock)
    out(x, 4)
    in_(pins, 1)
    jmp(pin, "done")
    jmp("l6")[1]
    in_(null, 32)
    label("l6")
    wait(1, pin, 0)[1]
    out(null, 4)
    wait(0, gpio, 15)
    pull(noblock)[3]
    jmp(not_x, "l11")
    label("l11")
    out(null, 4)
    label("done")
    jmp("done")

CASES.append((45, p45, 1, 3, 22, [2779096485, 0], {'rx': [], 'tx_left': 1, 'isr': 2147483648, 'x': 10, 'y': 22, 'osr': 1515870800}, 'autopush 0 at 5, autopull 1 at 16, in shifts right, out shifts left|    pull ifempty noblock|    out x, 4|    in pins, 1|    jmp pin done|    jmp l6 [1]|    in null, 32|l6:|    wait 1 pin 0 [1]|    out null, 4|    wait 0 gpio 15|    pull noblock [3]|    jmp !x l11|l11:|    out null, 4|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=16, in_shiftdir=0, out_shiftdir=1)
def p46():
    push()
    in_(x, 1)[1]
    push(noblock)[3]
    out(isr, 4)[3]
    label("done")
    jmp("done")

CASES.append((46, p46, 0, 4, 13, [2762379592, 4294967295, 3916246590], {'rx': [0, 0], 'tx_left': 2, 'isr': 8, 'x': 4, 'y': 13, 'osr': 172648724}, 'autopush 0 at 16, autopull 1 at 16, in shifts left, out shifts right|    push block|    in x, 1 [1]|    push noblock [3]|    out isr, 4 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=5, autopull=False, pull_thresh=8, in_shiftdir=0, out_shiftdir=1)
def p47():
    jmp(x_not_y, "l2")
    jmp(not_x, "l2")[3]
    label("l2")
    out(y, 8)[1]
    push(noblock)[1]
    push()[3]
    out(y, 8)[1]
    out(x, 32)
    mov(osr, reverse(null))[3]
    push(noblock)[1]
    mov(osr, reverse(isr))
    in_(pins, 1)
    out(x, 8)
    label("done")
    jmp("done")

CASES.append((47, p47, 0, 12, 17, [4294967295, 4294967295, 0, 2017187204], {'rx': [0, 0, 0], 'tx_left': 4, 'isr': 0, 'x': 0, 'y': 0, 'osr': 0}, 'autopush 0 at 5, autopull 0 at 8, in shifts left, out shifts right|    jmp x!=y l2|    jmp !x l2 [3]|l2:|    out y, 8 [1]|    push noblock [1]|    push block [3]|    out y, 8 [1]|    out x, 32|    mov osr, ::null [3]|    push noblock [1]|    mov osr, ::isr|    in pins, 1|    out x, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=32, in_shiftdir=0, out_shiftdir=1)
def p48():
    in_(osr, 32)[3]
    pull()
    push(noblock)[1]
    jmp(not_osre, "done")
    push()
    push()[3]
    in_(x, 31)
    in_(x, 31)
    mov(osr, invert(osr))
    in_(x, 5)[3]
    in_(pins, 1)[1]
    push(iffull)[1]
    label("done")
    jmp("done")

CASES.append((48, p48, 1, 26, 22, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 26, 'y': 22, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 32, in shifts left, out shifts right|    in osr, 32 [3]|    pull block|    push noblock [1]|    jmp !osre done|    push block|    push block [3]|    in x, 31|    in x, 31|    mov osr, ~osr|    in x, 5 [3]|    in pins, 1 [1]|    push iffull block [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p49():
    wait(0, gpio, 15)
    in_(null, 21)
    in_(x, 1)[1]
    pull(noblock)
    out(null, 4)
    pull()[1]
    out(x, 4)[1]
    push(noblock)[1]
    label("done")
    jmp("done")

CASES.append((49, p49, 1, 22, 27, [0], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 22, 'y': 27, 'osr': 0}, 'autopush 0 at 32, autopull 1 at 32, in shifts right, out shifts right|    wait 0 gpio 15|    in null, 21|    in x, 1 [1]|    pull noblock|    out null, 4|    pull block [1]|    out x, 4 [1]|    push noblock [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=1)
def p50():
    mov(osr, isr)
    jmp(pin, "l8")
    in_(y, 31)[1]
    in_(pins, 1)
    mov(y, invert(x))[3]
    pull(noblock)[1]
    in_(pins, 1)
    jmp(not_x, "done")[1]
    label("l8")
    jmp(x_dec, "done")[1]
    label("done")
    jmp("done")

CASES.append((50, p50, 0, 29, 5, [2147483649], {'rx': [], 'tx_left': 0, 'isr': 2, 'x': 28, 'y': 4294967266, 'osr': 2147483649}, 'autopush 0 at 31, autopull 0 at 32, in shifts right, out shifts right|    mov osr, isr|    jmp pin l8|    in y, 31 [1]|    in pins, 1|    mov y, ~x [3]|    pull noblock [1]|    in pins, 1|    jmp !x done [1]|l8:|    jmp x-- done [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=1)
def p51():
    jmp("done")
    push()[1]
    push(noblock)
    mov(isr, null)[3]
    in_(x, 8)
    mov(isr, invert(x))[1]
    in_(x, 3)
    label("done")
    jmp("done")

CASES.append((51, p51, 0, 20, 24, [], {'rx': [], 'tx_left': 0, 'isr': 0, 'x': 20, 'y': 24, 'osr': 0}, 'autopush 0 at 8, autopull 1 at 16, in shifts right, out shifts right|    jmp done|    push block [1]|    push noblock|    mov isr, null [3]|    in x, 8|    mov isr, ~x [1]|    in x, 3|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=1, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=1)
def p52():
    out(x, 4)
    out(isr, 1)
    jmp(not_y, "l3")[3]
    label("l3")
    out(isr, 32)
    out(x, 1)
    in_(isr, 8)
    label("done")
    jmp("done")

CASES.append((52, p52, 0, 4, 20, [0, 0], {'rx': [0], 'tx_left': 2, 'isr': 0, 'x': 0, 'y': 20, 'osr': 0}, 'autopush 1 at 1, autopull 0 at 31, in shifts left, out shifts right|    out x, 4|    out isr, 1|    jmp !y l3 [3]|l3:|    out isr, 32|    out x, 1|    in isr, 8|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=True, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p53():
    pull(ifempty)
    push(noblock)
    out(x, 16)
    mov(x, y)
    jmp(not_x, "l7")[3]
    jmp(y_dec, "l8")
    out(null, 8)[3]
    label("l7")
    out(isr, 8)
    label("l8")
    wait(1, pin, 0)
    mov(y, x)
    label("done")
    jmp("done")

CASES.append((53, p53, 0, 2, 8, [2147483649], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 8, 'y': 7, 'osr': 65536}, 'autopush 0 at 32, autopull 1 at 16, in shifts left, out shifts left|    pull ifempty block|    push noblock|    out x, 16|    mov x, y|    jmp !x l7 [3]|    jmp y-- l8|    out null, 8 [3]|l7:|    out isr, 8|l8:|    wait 1 pin 0|    mov y, x|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=1, autopull=False, pull_thresh=31, in_shiftdir=0, out_shiftdir=0)
def p54():
    in_(pins, 1)
    in_(osr, 8)[3]
    jmp(y_dec, "l6")[3]
    out(y, 1)
    out(x, 8)
    wait(0, gpio, 15)[3]
    label("l6")
    out(y, 32)[1]
    mov(x, reverse(y))
    jmp(not_osre, "l10")[3]
    pull(noblock)
    label("l10")
    mov(osr, invert(isr))
    label("done")
    jmp("done")

CASES.append((54, p54, 0, 1, 26, [4265780209, 982834800, 4294967295], {'rx': [], 'tx_left': 2, 'isr': 0, 'x': 0, 'y': 0, 'osr': 4294967295}, 'autopush 0 at 1, autopull 0 at 31, in shifts left, out shifts left|    in pins, 1|    in osr, 8 [3]|    jmp y-- l6 [3]|    out y, 1|    out x, 8|    wait 0 gpio 15 [3]|l6:|    out y, 32 [1]|    mov x, ::y|    jmp !osre l10 [3]|    pull noblock|l10:|    mov osr, ~isr|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=31, autopull=False, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p55():
    out(x, 16)
    out(null, 8)[3]
    out(null, 32)
    out(null, 29)
    out(isr, 32)
    jmp(y_dec, "l6")[3]
    label("l6")
    jmp(x_dec, "l8")
    mov(y, reverse(null))[1]
    label("l8")
    push()[1]
    pull()[1]
    push()
    in_(y, 3)[3]
    label("done")
    jmp("done")

CASES.append((55, p55, 0, 1, 28, [3081670805, 2147483649, 4294967295], {'rx': [0, 0], 'tx_left': 2, 'isr': 0, 'x': 4294967295, 'y': 0, 'osr': 3081670805}, 'autopush 0 at 31, autopull 0 at 32, in shifts right, out shifts left|    out x, 16|    out null, 8 [3]|    out null, 32|    out null, 29|    out isr, 32|    jmp y-- l6 [3]|l6:|    jmp x-- l8|    mov y, ::null [1]|l8:|    push block [1]|    pull block [1]|    push block|    in y, 3 [3]|done:|    jmp done'))

@rp2.asm_pio(autopush=True, push_thresh=8, autopull=True, pull_thresh=16, in_shiftdir=1, out_shiftdir=0)
def p56():
    wait(0, pin, 0)
    wait(0, pin, 0)[3]
    mov(y, isr)
    mov(isr, reverse(y))
    push()[3]
    out(isr, 32)
    jmp(pin, "l10")
    mov(y, null)[1]
    mov(isr, invert(isr))[1]
    out(null, 8)[3]
    label("l10")
    out(y, 1)
    label("done")
    jmp("done")

CASES.append((56, p56, 0, 14, 9, [2147483649, 689137516], {'rx': [0], 'tx_left': 0, 'isr': 2147483646, 'x': 14, 'y': 0, 'osr': 651089920}, 'autopush 1 at 8, autopull 1 at 16, in shifts right, out shifts left|    wait 0 pin 0|    wait 0 pin 0 [3]|    mov y, isr|    mov isr, ::y|    push block [3]|    out isr, 32|    jmp pin l10|    mov y, null [1]|    mov isr, ~isr [1]|    out null, 8 [3]|l10:|    out y, 1|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=16, autopull=True, pull_thresh=16, in_shiftdir=0, out_shiftdir=0)
def p57():
    jmp(y_dec, "done")
    jmp("done")[1]
    mov(y, invert(isr))
    in_(y, 32)[1]
    label("done")
    jmp("done")

CASES.append((57, p57, 1, 17, 11, [984563337, 2779096485], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 17, 'y': 10, 'osr': 984563337}, 'autopush 0 at 16, autopull 1 at 16, in shifts left, out shifts left|    jmp y-- done|    jmp done [1]|    mov y, ~isr|    in y, 32 [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=8, autopull=True, pull_thresh=32, in_shiftdir=1, out_shiftdir=0)
def p58():
    in_(null, 32)[3]
    mov(isr, y)
    out(isr, 8)[3]
    out(y, 8)
    mov(y, reverse(isr))[1]
    label("done")
    jmp("done")

CASES.append((58, p58, 1, 17, 27, [0, 0], {'rx': [], 'tx_left': 1, 'isr': 0, 'x': 17, 'y': 0, 'osr': 0}, 'autopush 0 at 8, autopull 1 at 32, in shifts right, out shifts left|    in null, 32 [3]|    mov isr, y|    out isr, 8 [3]|    out y, 8|    mov y, ::isr [1]|done:|    jmp done'))

@rp2.asm_pio(autopush=False, push_thresh=32, autopull=False, pull_thresh=31, in_shiftdir=1, out_shiftdir=0)
def p59():
    mov(x, y)[3]
    mov(y, x)
    jmp(y_dec, "l6")[1]
    out(null, 32)[1]
    mov(osr, reverse(y))
    pull(noblock)
    label("l6")
    push()
    mov(x, reverse(null))[3]
    jmp(x_not_y, "done")
    push(noblock)
    out(x, 1)[3]
    push()[1]
    label("done")
    jmp("done")

CASES.append((59, p59, 1, 10, 30, [], {'rx': [0], 'tx_left': 0, 'isr': 0, 'x': 0, 'y': 29, 'osr': 0}, 'autopush 0 at 32, autopull 0 at 31, in shifts right, out shifts left|    mov x, y [3]|    mov y, x|    jmp y-- l6 [1]|    out null, 32 [1]|    mov osr, ::y|    pull noblock|l6:|    push block|    mov x, ::null [3]|    jmp x!=y done|    push noblock|    out x, 1 [3]|    push block [1]|done:|    jmp done'))


if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch batch_02: %d programs, %d different" % (len(CASES), different))
