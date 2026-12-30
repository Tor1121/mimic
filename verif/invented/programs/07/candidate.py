"""Starling, answered by the chip alone. The processor does nothing after setup.

Machine 0  body    measures every low and high after the leader, checks their order, makes bytes
Machine 1  check   adds the bytes up, calculates the answer's bytes, gives the verdict
Machine 2  answer  keeps the answer in the store, adds up its check, sends it
Machine 3  frame   finds 50 us of high, measures the leader and every low that may be a seal

Machines 0, 1 and 2 have more program than 32 words: they change pages of the store.
All numbers of clocks are at 48 MHz. A run of N clocks is one that N samples of the wire show.

Limits. A run of k units lasts 52.8*k to 52.8*k + 14.4 clocks. A loop looks at the wire every
second clock, so a run is measured to within a clock or two. That is enough: legal and illegal
runs in the tests are 4.8 clocks apart.

Flags: 4 "a frame begins" (3 to 0), 5 "the leader was good" (3 to 0),
6 "the last low of 12 units was good" (3 to 0, cleared when a frame begins).

Words from 0 to 1: a byte is inverted in bits 31..24 above zeros. 0x000000FE is a good end at
a byte boundary, 0xFFFFFFFF a new frame.
Words from 1 to 2: bit 0 is 0 above a byte of the answer (bits 8..1). 1 is "answer", all ones
"a new request, forget the last one".
"""
from mimic import isa
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

SOURCE = """
; ---------------------------------------------------------------- machine 0
; Y is the number of units the run may still last, less one. OSR is 0 in the long high and the
; first low of a bit, all ones in the two runs between. Each unit takes one turn of 53 clocks:
; the wire must not change for 50, then it may for 18.

.program body               ; page 0
    wait 1 irq 5 [15]       ; the leader was good and the wire is high. Y = 0: one unit
.wrap_target
high:
    set x, 15
h1: jmp pin h2
    jmp dead                ; too short
h2: jmp x-- h1
    set x, 8
h3: jmp pin h4
    jmp fall
h4: jmp x-- h3
    jmp y-- high            ; one more unit
long:                       ; after the long high. Y = 0 if it was three units, -1 if it was longer
    jmp y-- dead
    set y, 0                ; the first low of a bit is one unit
    jmp low [11]
fall:
    mov x, osr
    jmp !x long
    in y, 1 [13]            ; the bit, inverted. Y is also right for the low that must follow:
                            ; 2 - v units after a high of 1 + v
low:
    set x, 15
l1: jmp pin dead            ; too short
    jmp x-- l1
    set x, 8
l2: jmp pin rise
    jmp x-- l2
    jmp y-- low
seal:                       ; too long for data, Y = -1: perhaps the seal. Machine 3 measures it
    jmp pin dead
    jmp seal
dead:
    set pins, EDGE
rise:
    jmp y-- dead            ; two units were due
    mov osr, ~osr [12]
    mov x, osr
    set y, 2                ; the long high: three units
    jmp !x high
    set y, 1                ; one or two units
.wrap

.program edge               ; page 1: the frame is over, for a good or a bad reason
    mov x, ~y
    jmp !x e1
    jmp over
e1: mov x, osr
    jmp !x e2               ; it was the first low of a bit
    jmp over
e2: mov x, status           ; machine 3 has set flag 6 when the low ended, 100 clocks ago
    jmp !x over
    mov x, ~null
    in x, 7                 ; with no unfinished byte these two make the one word 0x000000FE,
    in null, 24             ; else two words that end in eight zeros
public over:
    irq clear 4
    wait 1 irq 4            ; 50 us of high and a fall
    mov isr, ~null
    push noblock
    mov osr, null
    set y, 0
    set pins, BODY

; ---------------------------------------------------------------- machine 3
; Y and OSR hold two numbers of turns that SET cannot make.

.program frame
public start:               ; the machines start before the wires have power
    set x, 9 [3]
s1: jmp x-- s1 [3]
.wrap_target
high:
    wait 0 gpio 0           ; the timeout leaves from here
    mov x, osr
f1: jmp pin high
    jmp x-- f1              ; low for 630 or less
    set x, 8
f2: jmp pin twelve
    jmp x-- f2              ; to 649
f3: jmp pin high
    jmp f3
twelve:
    irq set 6
.wrap
public quiet:
    jmp pin quiet
    irq set 4
    irq clear 6
    mov x, y
g1: jmp pin high
    jmp x-- g1              ; low for 420 or less
    set x, 8
g2: jmp pin leader
    jmp x-- g2              ; to 439
    jmp f3
leader:
    irq set 5
    jmp high

; ---------------------------------------------------------------- machine 1
; Y counts the check down: c, less x + 17 for every byte. ISR keeps ~x[0].

.program first              ; page 2: the check byte
again:
    pull
    out x, 8
    jmp !x byte
    jmp again               ; an end or a new frame
byte:
    mov osr, ~osr
    out null, 16
    out y, 8
    mov isr, ~null          ; to machine 2: a new request
    push
    set pins, SECOND

.program second             ; page 3: x[0]
    pull
    out x, 8
    jmp !x byte
    set pins, FIRST         ; an end without payload, or a new frame
byte:
    mov osr, ~osr
    out null, 16
    out x, 8
    mov isr, ~x
    set pins, REST

.program rest               ; page 4: X is a byte of the payload
    mov osr, x
a1: jmp y-- a2              ; Y less X + 1
a2: jmp x-- a1
    set x, 15
b1: jmp y-- b2              ; and less 16
b2: jmp x-- b1
    mov x, osr
    mov osr, y              ; put the check aside
    mov y, isr
    jmp c2
c1: jmp y-- c2              ; ~x[0] - X is ~(x[0] + X)
c2: jmp x-- c1
    mov x, isr
    mov isr, ~y
    in null, 1
    push                    ; to machine 2: a byte of the answer
    mov isr, x
    mov y, osr
    pull
    out x, 8
    jmp !x byte
    set pins, FINISH
byte:
    mov osr, ~osr
    out null, 16
    out x, 8
.wrap

.program finish             ; page 5: an end or a new frame
    out x, 8
    jmp !x done
    set pins, FIRST
done:
    mov osr, y
    out x, 8
    jmp !x good
    set pins, FIRST         ; the check was wrong
good:
    set x, 1
    mov isr, x
    push                    ; to machine 2: answer
    set pins, FIRST

; ---------------------------------------------------------------- machine 2
; The store holds the answer from address 33 down: the check, the payload from 32, then a word
; with bit 0 set. The bytes are in bits 8..1. A word that is pushed with bit 26 set is written:
; bits 25..16 are the address. Y counts the check down from -1, ISR is the next address.

.program idle               ; page 6
again:
    pull
    out x, 1
    jmp !x again
    out x, 1
    jmp !x again
    set pins, FRESH

.program fresh              ; page 7: a new request
    mov y, ~null
    set x, 1
    mov isr, x
    in null, 5              ; 32
    set pins, COLLECT

.program collect            ; page 8
again:
    pull
    out x, 1
    jmp !x data
    out x, 1
    jmp !x go
    set pins, FRESH
go: set pins, CLOSE
data:
    out x, 8
    mov osr, isr
    mov isr, ~null
    in osr, 10
    in null, 7
    in x, 8
    in null, 1
    push
a1: jmp y-- a2              ; Y less the byte + 1
a2: jmp x-- a1
    set x, 15
b1: jmp y-- b2              ; and less 16
b2: jmp x-- b1
    mov x, osr
    jmp !x many
    jmp x-- n
n:  mov isr, x
    jmp again
many:                       ; 33 bytes: no answer
    set pins, IDLE

.program close              ; page 9: the last word and the check, then wait
    mov osr, isr
    mov isr, ~null
    in osr, 10
    set x, 1
    in x, 16
    push
    mov y, ~y
    in x, 1
    in x, 5                 ; 33
    in x, 5
    in null, 7
    in y, 8
    in null, 1
    push
    in x, 5
    in x, 5
    mov y, isr              ; 33
    set x, TURN
w:  jmp x-- w [15]
    set pins, SEND

.program send               ; page 10. Y is the address of the next byte
    mov pindirs, ~null      ; the leader: 482 clocks
    set x, 14
a:  jmp x-- a [31]
    mov pindirs, null [31]  ; one unit
    nop [17]
byte:
    mov isr, y
    push
    pull
    jmp y-- b
b:  out x, 1
    jmp !x bit
    mov pindirs, ~null      ; the seal: 642
    set x, 19
e:  jmp x-- e [31]
    mov pindirs, null
    set pins, IDLE
bit:
    mov pindirs, ~null [31] ; 60
    out x, 1 [27]
    mov pindirs, null [31]  ; 60, or 113 for a 1
    jmp !x c [27]
    nop [31]
    nop [20]
c:  mov pindirs, ~null [31] ; 113, or 60 for a 1
    jmp x-- d [27]
    nop [31]
    nop [20]
d:  mov pindirs, null [31]  ; 160, or 170 before the next byte
    nop [31]
    nop [31]
    nop [31]
    jmp !osre bit [31]
    jmp byte
"""
PAGES = "body edge first second rest finish idle fresh collect close send".split()
NAMES = {name.upper(): number for number, name in enumerate(PAGES)}
NAMES["TURN"] = 9           # 16 clocks each: the answer may not start before 12 us

LEADER_TURNS, SEAL_TURNS, PAUSE = 208, 314, 2396


def setup(desk):
    host = desk.host
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    for sm, name in enumerate(("edge", "first", "idle", "frame")):
        host.load_program(p[name], sm)

    # A page change writes pins 27 to 31. The wrap belongs to the machine, not to the page:
    # only the pages body and rest come to theirs.
    body = SMConfig.for_program(p["body"]).set_jmp_pin(0).set_set_pins(27, 5).set_in_shift(True, True, 8)
    body.set_mov_status(False, 0).set_status_irq(6)
    check = SMConfig.for_program(p["rest"]).set_set_pins(27, 5).set_tx_link()
    check.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    answer = SMConfig().set_set_pins(27, 5).set_out_pins(0, 1).set_tx_link()
    answer.set_in_shift(False, False, 32).set_out_shift(True, False, 9)
    for config in (body, check, answer):
        config.extctrl |= 1 << 29                                   # EXTCTRL.PAGES
    frame = SMConfig.for_program(p["frame"]).set_jmp_pin(0)
    frame.set_watchdog_ticks(p["frame"].public["quiet"], PAUSE)
    host.sm_init(0, body, p["edge"].public["over"])
    host.sm_init(1, check)
    host.sm_init(2, answer)
    host.sm_init(3, frame)
    for number, target in ((LEADER_TURNS, isa.MOVD_Y), (SEAL_TURNS, None)):
        host.put(3, number)
        host.sm_exec(3, isa.encode_pull())
        if target is not None:
            host.sm_exec(3, isa.encode_mov(target, 0, isa.SRC_OSR))
    host.look_up(2, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass
