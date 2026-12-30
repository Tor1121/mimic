"""Foxglove, answered by the chip alone. The processor does nothing after setup.

Machine 3  track    follows the masks on the three wires, finds 20 us of idle, the seal, the end
Machine 0  bits     measures every run and turns the runs into bytes
Machine 1  relay    measures the leader, gives each byte an address, then says what to calculate
Machine 2  sums     calculates check, answer and new state in the store, and sends the answer

Machines 1 and 2 have more program than 32 words: they change pages of the store.
All numbers of clocks are at 48 MHz (20.83 ns).

THE CHECK. z is the list of coded bytes, m its length, r = m // 2 the place of the check byte.
While the bytes arrive machine 2 keeps  acc = z[0] + sum of (z[i] - z[i-1])**2.  At the end
    acc + (z[0] - z[-1])**2 - (z[r] - z[r-1])**2 - (z[r+1] - z[r])**2 + (z[r+1] - z[r-1])**2
is the check that belongs to z without z[r], and must be z[r]. For m = 2 there is no z[r+1], but
then this holds exactly if z[1] == z[0], whatever is found in its place, and that is the rule.

THE STORE, lower half (machine 2 looks up and writes):
    0 to 255      the sum of two nibbles, addressed by both
    256 to 767    addressed by such sums of high and low nibbles: the byte S that they make,
                  and (S + 1)**2
    768 to 771    the state, negative; 832 the answer; 896 the check byte, for later
    1022 - i      coded byte i
A word of a byte b has b in two pieces, bits 15 to 12 (its high nibble, bits reversed) and 3 to 0,
to be the first operand, and a second byte in bits 11 to 4, to be the second one. In the word of a
coded byte that second byte is ~b, so that "add" means "subtract, less 1".
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

# Flags: 0 "the mask changed as it should" (3 to 0), 1 within machine 2, and from 1 to 2 "that was
# all", 3 "the power is on" (2 to 3, once), 4 "a fall after 20 us" (3 to 1),
# 5 "the seal ended in idle" (3 to 0),
# 6 "the next word, please" (2 to 1), 7 "the leader was good" (1 to 0).

# Two operands, the first in X, the second in OSR; the word of the result comes back in OSR.
ADD = """
    out null, 4
    in x, 4                 ; the low nibbles
    in osr, 4
    mov x, ::x
    out null, 4
    in x, 4                 ; the high nibbles
    in osr, 4
    pull
    mov x, ::osr            ; five bits, reversed
    pull
    in osr, 5
    in x, 5
    pull
"""

# X, OSR and Y are operands: Y becomes Y + (X + OSR + 1)**2, or the complement of that.
STEP = """
op:
""" + ADD + """
    jmp pin second
    irq set 1
    mov x, osr
    mov osr, y
    jmp op
second:
"""

SOURCE = """
.program track              ; machine 3. A is inverted: input 0 is 1 while A is low.
                            ; Input 30: all wires high. 26: only A low. 27: 0 while B is low and A is not
seal:
    wait 1 gpio 27          ; mask 2 is over
    jmp pin over
public again:
.wrap_target
    wait 1 gpio 30 [2]
idle:
    wait 0 gpio 30          ; after 20 us the timeout leaves from here
.wrap
public timeout:
    jmp pin armed
    jmp again
armed:
    jmp pin armed
    irq set 4
    set x, 4
    wait 0 gpio 26          ; the leader is over
    jmp pin released
    jmp again
byte:
    set x, 3
group:
    wait 0 gpio 26          ; mask 1 is over
    irq set 0
    jmp pin idle            ; it broke off
    wait 0 gpio 0 [1]       ; mask 3 is over
    irq set 0
    jmp pin idle
    wait 1 gpio 27 [1]      ; mask 2 is over
released:
    irq set 0 [1]
    wait 0 gpio 30          ; mask 0 is over
    irq set 0
    jmp x-- group
    mov osr, pins           ; after a whole byte: input 27, is it mask 2?
    out x, 1
    jmp !x seal
    jmp byte                ; if it is not mask 1 the group ends too early
over:                       ; the seal ended in idle
    irq set 5
    irq set 0
    jmp idle

.program bits               ; machine 0. OSR is all ones. A wait for a flag lasts 12 clocks at most
.wrap_target
group:
    set y, 3
run_a:                      ; the long run of this group is still to come
    set x, 1 [23]
check:
    jmp pin dead            ; too short
    wait 1 irq 0            ; 28 to 39 clocks, up to 2 later after some runs, or 31 more the second time
    jmp !x long
    jmp y-- run_a
public dead:
    in osr, 24              ; the word BAD. Four short runs come here, too
public hold:
    in null, 6              ; the gap will complete this to a word
wt: mov x, status
    jmp !x wt
    set y, 0 [31]
    jmp only_long [1]       ; the gap must be long
public late:
    jmp !x over
only_long:
    set x, 0 [15]
    jmp check
over:                       ; longer than two units. The first run of a group may be the seal
    set x, 3
    jmp x!=y dead
    set y, 1
    in y, 24                ; the word SEAL
    set x, 20
s:  jmp x-- s [13]
    jmp pin dead
    wait 1 irq 5            ; from 372 to 385 clocks
    in y, 24                ; the word GOOD
    jmp hold
run_b:                      ; the long one is behind us
    set x, 0 [24]
    jmp pin dead
    wait 1 irq 0
    jmp next_b
long:
    in y, 2                 ; ~v
next_b:
    jmp y-- run_b
.wrap

.program leader             ; machine 1, page 0
start:
    wait 1 irq 4
    irq clear 0
    irq clear 5
    set x, 29 [3]
a:  jmp x-- a [7]
    mov osr, pins           ; flag 0
    out x, 1
    jmp x-- start           ; shorter than 247
    mov osr, pins
    out x, 1
    jmp x-- good
    mov osr, pins
    out x, 1
    jmp x-- good
    mov osr, pins
    out x, 1
    jmp x-- good
    mov osr, pins           ; 259
    out x, 1
    jmp x-- good
    jmp start
good:
    irq set 7 [3]
    irq clear 7
    irq clear 0
    set y, 0
    set pins, RELAY

.program relay              ; machine 1, page 1: the address of the byte before, then the word of a byte
byte:
    jmp pin high
    irq set 0               ; C is low: one change too many
high:
    mov x, status           ; all ones while the queue is empty
    jmp x-- byte
    pull                    ; ~b on top, or below it a sign that the end has come. The first one is the gap
    in y, 10
    wait 1 irq 6
    push
    jmp y-- next_one
next_one:                   ; Y is ~(i + 1) now: the address of byte i, below a 1 that means "write"
    mov x, ~osr
    mov x, ::x
    in y, 11
    in x, 4
    out x, 8
    in x, 8
    mov x, ~x
    in x, 4
    wait 1 irq 6
    mov x, osr
    jmp !x more
    irq set 1
    push
    out x, 1
    jmp !x sealed
    set pins, FAIL
sealed:
    set pins, ENDS
more:
    push
    mov osr, ::y
    out null, 7
    out x, 1
    jmp x-- byte
    set pins, FLOOD         ; far too many

.program ends               ; machine 1, page 2: Y = ~(m + 1). The four squares of the end, as pairs of addresses
    mov x, ~y
    jmp x-- e1
e1: mov y, ~x               ; the last byte
    mov osr, x
    out x, 31
    mov x, ~x               ; r - 1
    mov isr, ~null
    in null, 1
    in y, 10
    wait 1 irq 6
    push                    ; first and last
    mov osr, y
    mov y, x
    jmp y-- e3
e3: in x, 10
    in y, 10
    wait 1 irq 6
    push                    ; r - 1 and r
    jmp y-- e4
e4: in x, 10
    in y, 10
    wait 1 irq 6
    push                    ; r - 1 and r + 1
    jmp x-- e5
e5: in x, 10
    in y, 10
    wait 1 irq 6
    push                    ; r and r + 1
    set pins, JUDGE

.program judge              ; machine 1, page 3: X = r, OSR = the last byte
    in x, 10
    wait 1 irq 6
    irq set 1
    push
    mov y, osr
    mov x, ~y
    jmp x-- j1
j1: jmp x-- j4
j4: mov osr, x              ; m - 2
    out x, 27               ; 0 for 2 to 33 bytes
    pull                    ; GOOD or BAD
    jmp !x j2
no:
    wait 1 irq 6
    push                    ; zero: silence
    set pins, LEADER
j2: out x, 1
    jmp !x yes
    jmp no
yes:
    jmp y-- j3
j3: in y, 11
    in null, 16             ; a zero after the last byte
    wait 1 irq 6
    push
    set x, 31               ; leave the store to machine 2 now
j5: jmp x-- j5 [7]
    set pins, LEADER

.program fail               ; machine 1, page 4: the message was damaged
    wait 1 irq 6
    irq set 1
    push
    wait 1 irq 6
    push
    set pins, LEADER

.program flood              ; machine 1, page 5: throw away the rest of a message that is much too long
    pull
    out null, 8
    mov x, osr
    jmp !x 0
    out x, 1
    jmp x-- f1
    pull                    ; there is a word after SEAL
f1: wait 1 irq 6
    push
    wait 1 irq 6
    irq set 1
    push
    set pins, FAIL

.program boot               ; machine 2, once: the 20 us after power-up begin with the power
    nop [31]
    nop [DELAY]
    irq set 3
    set pins, FIRST

.program first              ; machine 2, page 8
    irq clear 1
    irq set 6
    pull
    irq set 6
    pull                    ; the gap
    jmp pin nothing
    irq set 6
    pull
    irq set 6
    pull                    ; byte 0
    jmp pin nothing
    mov isr, osr
    push
    mov y, ~osr             ; acc = z[0]
    set pins, REPLY
nothing:
    set pins, SQUARES

.program reply              ; machine 2, page 9: the answer, ~y = -s[j] + ~x[0]
    set x, 24
    mov isr, x
    in null, 3
    in osr, 2
    push
    pull
    mov x, osr
    mov osr, ~y
""" + ADD + """
    set x, 29
    mov isr, x
    in null, 6
    in osr, 16
    set pins, BYTES

.program bytes              ; machine 2, page 10: every other byte
.wrap_target
    irq clear 1
    irq set 6
    pull                    ; the address of the byte before
    in osr, 10
    pull
    mov x, osr
    irq set 6
    pull                    ; this byte
    jmp pin all
    mov isr, osr
    push
""" + STEP + """
    mov y, osr
    jmp 0
all:
    set pins, SQUARES

.program squares            ; machine 2, page 11: pairs of addresses. The sign changes each time
    irq clear 1
    irq set 6
    pull
    jmp pin all
    in osr, 10
    out null, 10
    in osr, 10
    pull
    mov x, osr
    pull
""" + STEP + """
    mov y, ~osr
    jmp 0
all:
    set pins, VERDICT

.program verdict            ; machine 2, page 12: OSR has the address of the check byte
    in osr, 10
    pull
    set x, 30
    mov isr, x
    in null, 6
    in osr, 16              ; kept for page 14
    mov osr, ~osr
    out null, 4
    out x, 8
    mov osr, y
    out null, 4
    out y, 8
    irq set 6
    pull
    jmp x!=y no
    mov x, osr
    jmp !x no
    mov isr, osr
    push
    set x, 26
    mov isr, x
    in null, 5
    push
    pull
    mov y, ~osr             ; the answer
    irq clear 1
    set x, 1
    mov isr, x
    set pins, SEND
no:
    set pins, FIRST

.program send               ; machine 2, page 13. Pins B and C: ISR = B, ~ISR = C
    mov pindirs, isr [31]   ; leader, 285 clocks
    set x, 11
a:  jmp x-- a [20]
    mov pindirs, null [31]  ; gap, 66
    nop [30]
byte:
    mov osr, y
    out null, 4
group:                      ; a short run is 32 or 33 clocks, 37 before the second byte; a long one 32 more
    out x, 2
    mov pindirs, isr [31]
    jmp x-- g1
    nop [31]
g1: mov pindirs, ~null [31]
    jmp x-- g2
    nop [31]
g2: mov pindirs, ~isr [31]
    jmp x-- g3
    nop [31]
g3: mov pindirs, null [28]
    jmp x-- g4
    nop [31]
g4: jmp !osre group         ; "empty" is 12 bits
    jmp pin seal
    irq set 1               ; the check of one byte is that byte
    jmp byte
seal:
    mov pindirs, ~isr [31]  ; 378
    set x, 22
b:  jmp x-- b [14]
    mov pindirs, null
    set pins, SUM

.program sum                ; machine 2, page 14: all coded bytes less the check byte, less 1
    set x, 28
    mov isr, x
    in null, 5
    push
    pull
    mov x, osr
    set y, 1
    mov y, ~y               ; byte 0
again:
    in y, 10
    pull
    mov isr, osr
    mov osr, x
    mov x, isr
    mov isr, null
    jmp !x done             ; the zero after the last byte
""" + ADD + """
    mov x, osr
    jmp y-- again
done:
    set pins, KEEP

.program keep               ; machine 2, page 15: s[j], negative
    mov osr, ~osr
    out null, 4
    out x, 8
    set y, 1
    mov y, ~y
    in y, 10
    pull
    set y, 28
    mov isr, y
    in null, 4
    in osr, 2
    mov y, isr
    mov isr, y
    mov osr, ::x
    out null, 24
    in osr, 4
    in x, 12
    set pins, FIRST
"""
PAGES = dict(LEADER=0, RELAY=1, ENDS=2, JUDGE=3, FAIL=4, FLOOD=5, FIRST=8, REPLY=9, BYTES=10, SQUARES=11,
             VERDICT=12, SEND=13, SUM=14, KEEP=15)
STATE, ANSWER = 768, 832
DELAY = 8


def reverse(value, bits):
    return int(format(value, "0%db" % bits)[::-1], 2)


def word(first, second):
    return reverse(first >> 4, 4) << 12 | second << 4 | first & 15


def tables():
    nibbles = [reverse(a + b, 5) << 11 | (a + b) % 16 + 8 for a in range(16) for b in range(16)]
    bytes_ = [word((s + 1) ** 2 % 256, s) for h in range(16) for l in range(32) for s in [(16 * h + l) % 256]]
    return nibbles + bytes_


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in PAGES.items()) + ".define DELAY %d\n" % DELAY + SOURCE)
    host.store_write(0, tables())
    host.store_write(STATE, [word(-s % 256, 0) for s in (4, 8, 15, 16)])
    host.store_write(ANSWER, [0])
    host.store_write(1023 - 128, [word(0, 255)] * 129)
    host.store_banks(host=1, pages=1)
    for name, page in PAGES.items():
        host.store_page(page, p[name.lower()])
    host.load_program(p["bits"], 0)
    host.load_program(p["leader"], 1)
    host.load_program(p["boot"], 2)
    host.load_program(p["track"], 3)
    bus.write(R.PAD_IN_INV, 1)
    host.pin_match({0: 1, 1: 1, 2: 1})
    host.pin_match({0: 0, 1: 1, 2: 1}, second=True)
    host.coder_config(nrzi=False, stuff=0, pair=0)      # only for input 27

    bits = SMConfig.for_program(p["bits"]).set_jmp_pin(16).set_in_shift(True, True, 8)
    bits.set_mov_status(False, 0).set_status_irq(7).set_watchdog_ticks(p["bits"].public["late"], 12)
    relay = SMConfig().set_jmp_pin(2).set_in_pins(17).set_mov_status(False, 1).set_set_pins(27, 5)
    relay.set_in_shift(False, False, 32).set_out_shift(False, False, 32).set_tx_link()
    sums = SMConfig().set_jmp_pin(17).set_set_pins(27, 5).set_out_pins(1, 2).set_in_shift(False, True, 8)
    sums.set_out_shift(True, False, 12).set_tx_link()
    for c in (relay, sums):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    track = SMConfig.for_program(p["track"]).set_jmp_pin(30).set_in_pins(27).set_out_shift(True, False, 32)
    track.set_watchdog_ticks(p["track"].public["timeout"], 953)

    host.sm_init(0, bits, p["bits"].public["hold"])
    host.sm_init(1, relay)
    host.sm_init(2, sums)
    host.sm_init(3, track, p["track"].public["again"])
    host.sm_exec(0, isa.encode_mov(isa.MOVD_OSR, isa.MOV_OP_INVERT, isa.SRC_NULL))
    host.sm_exec(3, isa.encode_wait(1, isa.WAIT_IRQ, 3))
    host.look_up(2, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass
