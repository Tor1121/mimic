"""Mosslight, answered by the chip alone. The processor does nothing after setup.

Machine 0  body    measures the leader, every gap, every bit and the seal; two samples of the wires a bit
Machine 1  decode  turns samples into bytes, keeps the sum, gives the verdict at the seal
Machine 2  answer  writes the turned bytes and their sum to the store while the request arrives, then sends
Machine 3  guard   finds 50 us of idle and watches that A and B never change over directly or are low together

Input pin 26 is "A and B are high" (idle). Flag 4: the wires did something illegal since the
last pause. Flag 5: this low is the first one after a pause, and it is A alone.
A clock is 1/48 us. t0 is the clock in which a machine sees a fall, t1 a rise. "n" counts
samples of the wires. The limits written below are in samples; REPORT.md lists them.
Machines 1 and 2 have more program than 32 words and change pages of the store.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

SOURCE = """
.program body               ; machine 0. Y = 29. The watchdog ends a wait after 19 clocks
dead:
    mov isr, null           ; the word 0: this message is nothing
end:
    push                    ; after a right seal: the samples behind the last whole byte
public start:
a0: jmp pin a1              ; wait for idle, then for any fall
    jmp a0
a1: jmp pin a1
    set x, 28 [12]          ; t0 + 1
c1: jmp pin a1 [11]         ; the leader: low for 418 or less is none
    jmp pin a1
    jmp x-- c1
    set x, 9
e1: jmp pin e2              ; to 439
    jmp x-- e1
    jmp a0
e2: mov x, status           ; was it A, and the first low after a pause?
    jmp !x a1
.wrap_target
    set x, 31 [4]           ; a gap, t1 + 3, or t1 + 4 after the leader
h1: jmp pin h2
    jmp dead                ; idle for 101 or less
h2: jmp x-- h1 [1]
    wait 0 gpio 26          ; t1 + 104: to 122. The timeout leaves for late with X = -1
    in pins, 2              ; A low: 10, B low: 01. The sixteenth sample sends the word
    set x, 23
l1: jmp pin dead            ; low for 49 or less
    jmp x-- l1
    mov x, y
lw: wait 1 gpio 26          ; t0 + 52: to 70. After j timeouts: from 51 + 20j to 70 + 20j
    jmp x!=y seal [1]
.wrap
seal:
    jmp !x end              ; j = 29: 631 to 650
    jmp dead
public late:
    jmp x-- lw
    jmp dead

.program guard              ; machine 3. The watchdog ends a wait after PAUSE clocks
public start:               ; it starts before the wires have power
    set x, START
s1: jmp x-- s1 [1]
    jmp w
public quiet:
    irq clear 4
    wait 0 gpio 26
    mov osr, pins
    out null, 1
    out x, 1
    jmp !x run              ; B is low
    irq set 5
run:                        ; X, Y = the wires
    mov osr, pins
    out x, 2
    mov y, x
    jmp !x bad              ; both are low
    jmp l
idle0:                      ; idle since 0 to 2 clocks
    nop [1]
idle2:                      ; idle since 2 or 3 clocks
    nop [10]
    irq clear 5
    jmp pin w
    jmp bad                 ; idle for less than about 12 clocks
w:  wait 0 gpio 26          ; 16 to 18 clocks after the rise
    jmp run
ch: jmp pin idle2
bad:
    irq set 4
    mov y, x
.wrap_target
l:  jmp pin idle0
    mov osr, pins
    out x, 2
    jmp x!=y ch
.wrap

.program decode             ; machine 1, page 0. ISR = sum of the bytes before the last, last byte. Y = last byte
word:
    pull
    out null, 16
sym:
    out x, 2
    jmp !x special          ; no whole byte: the message is over
    jmp x-- s1
s1: jmp x-- same            ; A: the bit is as the one before
    mov y, ~y               ; B: it is the other
same:
    in y, 1
    jmp !osre sym
    mov osr, isr
    mov isr, null
    in osr, 8
    in osr, 8
    push                    ; the byte twice, to machine 2
    out null, 8
    out x, 8                ; the sum
    out y, 8                ; what was the last byte
    mov x, ~x
ad: jmp y-- ad2
    jmp ad3
ad2:
    jmp x-- ad
ad3:
    mov isr, ~x
    out y, 8
    in y, 8
    jmp word
special:
    mov y, status           ; flag 4
    set pins, VERDICT

.program verdict            ; machine 1, page 1
    out x, 14
    jmp !x bad
    jmp x-- v1
v1: jmp !x v2               ; exactly one sample since the last whole byte, the seal, and it was B
bad:
    set x, 1
    mov isr, x
    in null, 16             ; to machine 2: 1 above two bytes: silence
    jmp tell
v2: jmp !y v3
    jmp bad
v3: mov osr, isr
    out null, 16
    out x, 8
    out y, 8
    jmp x!=y bad            ; the check
    mov y, ~y
    mov isr, ~null          ; ones above the inverted check, twice: answer
    in y, 8
    in y, 8
tell:
    push
    mov isr, null
    mov y, null
    set pins, DECODE

.program init               ; machine 2, page 2
    set y, 21
    mov isr, y
    set y, 2
    in y, 2
    mov x, ~isr             ; X = -87 - sum of the turned bytes
    mov y, ~null            ; the address, from 1023 down
    set pins, RECV

.program recv               ; machine 2, page 3
tk: pull                    ; two times the byte b
    mov isr, ~null          ; bit 26: a write
    in y, 10
    in null, 8
    out null, 7
    in osr, 8               ; b turned left by one bit
    push
    mov isr, y
    out y, 8
l:  jmp y-- m
    jmp d
m:  jmp x-- l
d:  out null, 1
    out y, 1
    jmp !y byte
    set pins, CLOSE         ; ISR = the address, OSR = 1 or 0: answer or not
byte:
    mov y, isr
    jmp y-- tk

.program close              ; machine 2, page 4
    out y, 1
    jmp !y no
    mov y, ~isr             ; the number of coded bytes
    jmp y-- c1
no: set pins, INIT
c1: jmp y-- c2
    jmp no
c2: mov osr, y
    out null, 5
    out y, 27
    jmp !y yes              ; 2 to 33
    jmp no
yes:
    mov y, isr              ; behind the check: the end mark, a high byte that is not zero
    mov isr, ~null
    in y, 10
    in y, 16
    push
    mov y, ~y
    jmp y-- z
z:  mov y, ~y
    mov isr, ~null          ; in the place of the check: the check of the answer
    in y, 10
    in null, 8
    mov x, ~x
    in x, 8
    push
    set x, 31
dl: jmp x-- dl [11]         ; the answer may start 12 us after the request, not before
    set pins, SEND

.program send               ; machine 2, page 5. X = the bit before, Y = the bit, ISR = the address
    mov pindirs, ~null [31] ; leader, 481 clocks
    set x, 27
a:  jmp x-- a [15]
    mov pindirs, null [31]
    mov y, ~null [31]
    mov x, null [31]
    jmp fetch [4]
pad:
    nop [13]
bit:
    out y, 1
    mov pindirs, ~null [31] ; 60 clocks
    nop [25]
    jmp x!=y two
off:
    mov pindirs, null [31]  ; about 111
    mov x, y [31]
    jmp !osre pad [31]
    mov y, isr
    jmp y-- f
f:  mov isr, null
fetch:
    in y, 10
    push
    pull
    mov osr, ::osr
    mov isr, y
    out y, 8
    jmp !y bit
    mov pindirs, ~null [31] ; seal, 641 clocks
    set x, 31
b:  jmp x-- b [18]
    mov pindirs, null
    set pins, INIT
two:
    nop [31]                ; 112 clocks
    jmp off [19]
"""
PAGES = "decode verdict init recv close send".split()
PAUSE = 2381                # clocks: idle for 2397 to 2399 is a pause, 2396 is none, 50000 ns are 2400
START = 28                  # the first pause is counted from power-up


def setup(desk):
    host = desk.host
    names = {name.upper(): page for page, name in enumerate(PAGES)}
    names["START"] = START
    p = assemble("".join(".define %s %d\n" % item for item in names.items()) + SOURCE)
    host.store_banks(host=1, pages=1)       # the programs in one half of the store, the answer in the other
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    for machine, name in enumerate(("body", "decode", "init", "guard")):
        host.load_program(p[name], machine)
    host.pin_match({0: 1, 1: 1})

    body = SMConfig.for_program(p["body"]).set_in_pins(0).set_jmp_pin(26).set_in_shift(False, True, 16)
    body.set_mov_status(False, 0).set_status_irq(5).set_watchdog_ticks(p["body"].public["late"], 19)
    decode = SMConfig().set_set_pins(27, 5).set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    decode.set_mov_status(False, 0).set_status_irq(4).set_tx_link()
    answer = SMConfig().set_set_pins(27, 5).set_out_pins(1, 1).set_in_shift(False, False, 32)
    answer.set_out_shift(True, False, 16).set_tx_link()
    for paged in (decode, answer):
        paged.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    guard = SMConfig.for_program(p["guard"]).set_in_pins(0).set_jmp_pin(26).set_out_shift(True, False, 32)
    guard.set_watchdog_ticks(p["guard"].public["quiet"], PAUSE)

    host.sm_init(0, body, p["body"].public["start"])
    host.sm_exec(0, isa.encode_set(isa.SET_Y, 29))
    host.sm_init(1, decode)
    for register in (isa.MOVD_Y, isa.MOVD_ISR):
        host.sm_exec(1, isa.encode_mov(register, 0, isa.SRC_NULL))
    host.sm_init(2, answer)
    host.sm_init(3, guard, p["guard"].public["start"])
    host.look_up(2, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass                    # the chip does everything
