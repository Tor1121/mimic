"""Puffin (sheet 06), answered by the chip alone. The processor does nothing after setup.

Machine 0  body     measures every run after the leader and turns runs into symbols
Machine 1  bytes    turns symbols into bytes, adds them up, counts them, looks at the seal
Machine 2  answer   counts ones and finds the largest byte with tables in the store while the
                    request arrives, compares the check, calculates the answer and sends it
Machine 3  watch    finds 50 us of idle, measures the leader, notices a mask that changes
                    into another one without idle between them

Machines 1 and 2 have more program than 32 words: they change pages of the store.
All numbers of clocks are at 48 MHz. "Seen" is a run in samples of the chip's own clock.
A run marked k=1 is seen as 52 to 68 samples, k=2 105 to 121, the leader 422 to 437, the seal
633 to 648, and 50 us of idle are 2400. The nearest wrong run is at least three samples away.

Pads 0, 1, 2 are the wires A, B, C, and read inverted: 1 is a sunk wire. So a mask of the
sheet is what `in pins, 3` reads. Input 26 is "all released", input 30 is "only A is sunk".
Flags: 0 "this byte is the check" (1 to 2), or "the check has a damaged symbol" (inside 2),
4 "the leader was good" (3 to 0), 5 "damaged" (2 and 3 to 1), 6 "the next word, please"
(2 to 1), 7 is always set: input 23 is the constant 1.
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

SOURCE = """
.program body               ; machine 0. A symbol is 4 bits: its mask, and a 1 if it was a run of k=1
.wrap_target
gap:                        ; the wires are idle. 7 clocks after the release, or 6 to 8 after the leader
    set x, 21
g1: jmp pin g2              ; idle for 50 or less: damaged
public dead:
    mov x, status           ; until the leader was good
    jmp !x dead
    mov isr, ~null          ; the word START
    push
.wrap
g2: jmp x-- g1
    wait 0 gpio 26          ; idle for 70 or more: the timeout leaves for late
    in pins, 3              ; the mask
    set y, 1
    set x, 23
s1: jmp pin dead            ; k=1: 50 or less. k=2: 103 or less
    jmp x-- s1
    wait 1 gpio 26          ; to 69, or to 122. Then the timeout
    in y, 1                 ; the fourth symbol sends the word
    jmp gap [4]
public late:
    jmp pin dead            ; it was a gap
    jmp y-- more
    set y, 2                ; longer than k=2: only the seal is left
t0: set x, 16
t1: jmp pin dead            ; 631 or less
    jmp x-- t1 [8]
    jmp y-- t0
    set x, 3
u:  jmp pin sealed
    jmp x-- u               ; to 649
    jmp dead
sealed:
    in y, 16                ; Y is all ones: this sends the word SEAL
    jmp dead
more:
    set x, 14 [1]
    jmp s1

.program watch              ; machine 3. ISR is zero whenever it comes to idle
public armed:               ; idle for 2396 to 2399 (the timeout), and the next fall
    wait 0 gpio 26
    set y, 6
e0: set x, 28
e:  jmp pin e2              ; only A for 419 or less: no leader
    jmp idle [1]
e2: jmp x-- e
    jmp y-- e0
    set x, 8
f:  jmp pin f2              ; to 439
    irq set 4
    irq clear 5
    irq clear 4
idle:                       ; 3 to 6 clocks after the release
    wait 0 gpio 26
busy:
    in pins, 3
    mov y, isr
.wrap_target
l:  mov isr, null
    in pins, 3
    mov x, isr
    jmp x!=y other
.wrap
f2: jmp x-- f
    jmp busy
other:
    jmp !x idle
    mov y, x
    irq set 5               ; from one mask into another
    jmp l
public start:               ; the machines start before the wires have power
    set x, 30 [11]
p:  jmp x-- p
    jmp idle

.program main               ; machine 1, page 0: a word of machine 0
; ISR: the byte before (its symbols, 16 bits, and its value, 8 bits), or 0
; Y: bits 14 to 0 count down by the sum of the bytes, bits 31 to 16, reversed, by their number
    pull
    out x, 16
    jmp !x data
    set pins, CONTROL
data:
    wait 1 irq 6
    push                    ; the byte before was not the check. 0: a new frame
    mov isr, osr
d:  out null, 1
    out x, 2                ; masks 1, 2, 4, 7 are 0, 1, 2, 3 without their lowest bit
    in x, 2
    out null, 1
    jmp !osre d
    mov y, ::y
    jmp y-- n
n:  mov y, ::y
    mov osr, isr
    out null, 7
    out x, 1
    jmp !x small
    mov osr, ~isr           ; 128 and more: the other way round, 256 - b
    out x, 7
    mov y, ~y
b1: jmp y-- b2
b2: jmp x-- b1
    mov y, ~y
    jmp 0
small:
    mov osr, isr
    out x, 7
    jmp s2
s1: jmp y-- s2
s2: jmp x-- s1
    jmp 0

.program control            ; machine 1, page 1: START or SEAL
    mov osr, x
    out x, 15               ; zero: only C was sunk, and no symbol was left over
    jmp !x whole
    jmp fresh
whole:
    jmp pin fresh           ; damaged
    irq set 0
    wait 1 irq 6
    mov osr, isr
    push                    ; the check
    out x, 8
    mov y, ~y
    jmp u1
u2: jmp y-- u1              ; the check is not in the sum
u1: jmp x-- u2
    mov osr, ::y
    out x, 16               ; the number of bytes: 2 to 33
    jmp x-- c1
c1: jmp x-- c2
c2: mov osr, null
c3: jmp x-- c4
    mov isr, y
    wait 1 irq 6
    push                    ; the sum
fresh:                      ; after START X is 15 ones. After a seal Y does not matter, START follows
    mov isr, ~null
    in null, 1
    in x, 15
    mov y, isr
    mov isr, null
    set pins, MAIN
c4: out null, 1
    jmp !osre c3
    jmp fresh

.program largest            ; machine 2, page 2: Y is the largest byte so far
    irq set 6
    pull
    jmp pin check
    mov x, osr
    jmp !x frame
    out null, 4             ; compare the high halves
    in osr, 4
    mov osr, y
    out null, 4
    in osr, 4
    push
    pull
    out null, 5
    out pc, 5
public same:                ; and the low ones
    in x, 4
    in y, 4
    push
    pull
    out null, 10
    out pc, 5
public larger:
    mov y, x
public keep:
    set pins, ONES
check:
    set pins, CHECK
frame:
    set pins, FRAME

.program frame              ; machine 2, page 3: a new request
    in pins, 1              ; write 0 at address 256
    in null, 1
    in pins, 1
    in null, 24
    push
    mov y, null
    set pins, LARGEST

.program ones               ; machine 2, page 4: address 256 counts down by the ones of every byte
    in pins, 1
    in null, 8
    push                    ; four questions: the count,
    mov osr, x
    out null, 8
    in osr, 8
    push                    ; the first two symbols,
    out null, 8
    in osr, 8
    push                    ; the other two,
    in pins, 1
    push                    ; and address 1 leads to done
    pull
    out x, 16
t:  pull
    out pc, 5
public bad:                 ; a symbol that does not exist
    irq set 5
public steps:
    jmp x-- a1
a1: jmp x-- a2
a2: jmp x-- a3
a3: jmp x-- a4
a4: jmp t
public done:
    in pins, 1
    in null, 1
    in pins, 1
    in null, 8
    in x, 16
    push
    set pins, LARGEST

.program check              ; machine 2, page 5: the check has arrived. The table leads to
    irq clear 0             ; the same addresses as in the page before
    mov x, osr
    out null, 8
    in osr, 8
    push
    out null, 8
    in osr, 8
    push
    in pins, 1
    push
    in pins, 1
    in null, 8
    push
t:  pull
    out pc, 5
    nop
public bad:
    irq set 0
public steps:
    nop
    nop
    nop
    nop
    jmp t
public done:
    pull                    ; 0 less the ones
    jmp pin wrong
    set pins, VERDICT
wrong:
    irq clear 0
    set pins, LARGEST       ; the sum that comes yet does no harm there

.program verdict            ; machine 2, page 6: is the check, less the ones, the largest byte?
    in y, 8                 ; ISR keeps the largest byte alone
    mov y, x
    mov osr, ~osr
    out x, 8                ; the ones - 1. No ones at all are 256 here, which is the same
a:  jmp y-- b
b:  jmp x-- a
    mov osr, y
    out x, 8
    mov y, isr
    mov isr, null
    jmp x!=y wrong
    set pins, SUM
wrong:
    set pins, LARGEST       ; the sum that comes yet does no harm there

.program sum                ; machine 2, page 7: the sum has arrived. Is it larger than the largest byte?
    irq set 6               ; the table leads to the same addresses as in page 2
    pull
    mov x, osr
    jmp !x frame            ; no sum: there were too many bytes, and this is the next request
    out null, 4
    in osr, 4
    mov osr, y
    out null, 4
    in osr, 4
    push
    pull
    out null, 5
    out pc, 5
    nop
public same:
    in x, 4
    in y, 4
    push
    pull
    out null, 10
    out pc, 5
public larger:
    irq set 0
public keep:
    in pins, 1
    in pins, 1
    in x, 8
    push                    ; how many ones has the sum,
    in pins, 1
    in pins, 1
    in y, 8
    push                    ; and the largest byte?
    set pins, FINAL
frame:
    set pins, FRAME

.program final              ; machine 2, page 8: the check of the answer
    in pins, 1
    in null, 1
    in x, 8
    push                    ; the symbols of the sum,
    in pins, 1
    in null, 1
    in y, 8
    push                    ; of the largest byte
    jmp pin c1
    jmp c2
c1: mov y, x                ; the larger of the two goes into the check
c2: irq clear 0
    mov y, ~y
    pull
    out x, 16
    jmp a2
a1: jmp y-- a2
a2: jmp x-- a1
    pull
    out x, 16
    jmp b2
b1: jmp y-- b2
b2: jmp x-- b1
    mov y, ~y
    in pins, 1
    in null, 1
    in y, 8
    push                    ; and of the check
    set pins, SEND

.program send               ; machine 2, page 9
    set x, 4
    mov pindirs, x          ; C for 482 clocks
    set x, 14
l:  jmp x-- l [31]
    mov pindirs, null [31]  ; 60. The other pauses are 59 or 61
    set y, 2 [26]
byte:
    pull
symbol:
    out pindirs, 3 [31]     ; 58
    out x, 1 [24]
    jmp !x off
    nop [31]                ; or 113
    nop [22]
off:
    mov pindirs, null [31]
    nop [24]
    jmp !osre symbol [1]
    jmp y-- byte
    set x, 1
    mov pindirs, x          ; A for 642
    set x, 19
s:  jmp x-- s [31]
    mov pindirs, null
    set pins, LARGEST
"""
PAGES = "main control largest frame ones check verdict sum final send".split()
NAMES = {name.upper(): page for page, name in enumerate(PAGES)}
SYMBOLS, HOWMANY = 512, 768


def ones(b):
    return bin(b).count("1")


def tables(p):
    """0: two symbols, or two halves of bytes to compare, to addresses in the program of machine 2.
    512: a byte to the four symbols of the answer. 768: a byte to the number of its ones."""
    value = {0b1001: 0, 0b1010: 1, 0b1100: 2, 0b0111: 3}
    at = p["ones"].symbols
    if any(at[name] != p["check"].symbols[name] for name in ("bad", "steps", "done")):
        raise ValueError("the two pages must have the same addresses")
    look = p["largest"].symbols
    if any(look[name] != p["sum"].symbols[name] for name in ("same", "larger", "keep")):
        raise ValueError("these two as well")
    store = [0] * 1024
    for i in range(256):
        a, b = i & 15, i >> 4
        if a in value and b in value:
            go = at["steps"] + 4 - ones(value[a]) - ones(value[b])
        else:
            go = at["done"] if i == 1 else at["bad"]
        high = look["larger"] if b > a else look["same"] if a == b else look["keep"]
        low = look["larger"] if b >= a else look["keep"]
        store[i] = go | high << 5 | low << 10
        word = 0
        for k in range(4):
            v = i >> 6 - 2 * k & 3
            word |= (4, 2, 1, 15)[v] << 4 * k       # A is weight 1 here, and 8 is the longer run
        store[SYMBOLS + i] = word
        store[HOWMANY + i] = ones(i)
    return store


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    host.store_write(0, tables(p))
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    host.load_program(p["body"], 0)
    host.load_program(p["main"], 1)
    host.load_program(p["frame"], 2)
    host.load_program(p["watch"], 3)
    bus.write(R.IRQ, 0x7F)
    bus.write(R.IRQ_FORCE, 1 << 7)
    bus.write(R.PAD_IN_INV, 0b111)
    host.pin_match({0: 0, 1: 0, 2: 0})
    host.pin_match({0: 1, 1: 0, 2: 0}, second=True)

    body = SMConfig.for_program(p["body"]).set_jmp_pin(26).set_in_pins(0).set_in_shift(True, True, 16)
    body.set_mov_status(False, 0).set_status_irq(4).set_watchdog_ticks(p["body"].public["late"], 18)
    main = SMConfig().set_jmp_pin(21).set_set_pins(27, 5).set_in_shift(False, False, 32)
    main.set_out_shift(True, False, 32).set_tx_link()
    answer = SMConfig().set_jmp_pin(16).set_set_pins(27, 5).set_out_pins(0, 3).set_in_pins(23)
    answer.set_in_shift(False, False, 32).set_out_shift(True, False, 16).set_tx_link()
    for c in (main, answer):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    watch = SMConfig.for_program(p["watch"]).set_jmp_pin(30).set_in_pins(0).set_in_shift(False, False, 32)
    watch.set_watchdog_ticks(p["watch"].public["armed"], 2394)
    host.sm_init(0, body, p["body"].public["dead"])
    host.sm_init(1, main)
    host.sm_init(2, answer)
    host.sm_init(3, watch, p["watch"].public["start"])
    host.look_up(2, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass
