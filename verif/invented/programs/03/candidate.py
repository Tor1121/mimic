"""Lime Kite, answered by the chip alone. The processor does nothing after setup.

Machine 3  watch    finds 50 us of idle, measures the leader, and reports a wire that changes
                    where only a release is allowed
Machine 0  receive  measures every other low and every gap, makes bytes, checks the seal
Machine 1  check    adds up the request, compares its check byte, gives the verdict
Machine 2  answer   calculates the answer in the store while the request arrives, then sends it

Machines 1 and 2 have more program than 32 words: they change pages of the store.

The wires are read inverted, so a pin reads 1 while it is sunk and the two pins are the mask.
Pin 26 is "idle" (both high), pin 30 is "mask 1 and nothing else". Both are a clock older than the pads.

The check of a list is the sum of its running sums if the list is taken in the order of the
wire (last byte first), because the byte sent first is then counted once in every one of them:
    s += a, c += s  for each byte a
So nobody has to know the length before the end, and the answer leaves in the order in which
the request came.

Numbers of clocks are at 48 MHz. "D" is the length of a run as the chip samples it.
Flags: 4 "the leader is long enough" (3 to 0), 5 "not a clean run" (3 to 1),
6 "the next word, please" (2 to 1), 7 "the wires get power now" (1 to 3, once).
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

SOURCE = """
; Machine 0. Y is always 7FFFFFFF. The OSR counts lows: empty after the first one and after every eighth
; one that follows, so it is empty at the seal if the bytes are whole.
; To machine 1: a byte, or FFFFFFFF for a good end, and 7FFFFFFF whenever reception is over.
.program receive
end:
    jmp !osre dead          ; the bits are no whole bytes
    in y, 31                ; bit 31 is the wire of the seal: B gives FFFFFFFF, A gives 7FFFFFFF
.wrap_target
dead:
    in y, 32                ; over, and nothing counts until the next leader
public hold:
    mov x, status
    jmp !x hold
    mov osr, null [3]
    jmp pin dead            ; leader: D of 418 or less
    out null, 28
    jmp w0
gap:
    set x, 23
g1: jmp pin g2
    jmp dead                ; gap: D of 48 or less
g2: jmp x-- g1
    set x, 9
g3: jmp pin g4
    jmp !osre l1            ; the wire fell
    mov osr, null
l1: out null, 4
    in pins, 1              ; is it B? Then the bit is 1
    set x, 31 [3]
b1: jmp pin dead            ; low: D of 101 or less
    jmp x-- b1 [1]
w0: set x, 8
b2: jmp pin gap             ; a bit: D up to 120. A leader comes here too, and may last to 437
    jmp x-- b2
    wait 1 gpio 26          ; the seal, or an error. The timeout leaves for late
    jmp dead                ; D from 124 to 629
public late:
    set x, 9
e1: jmp pin end             ; D from 633 to 648
    jmp x-- e1
.wrap
g4: jmp x-- g3
    jmp dead                ; gap: D of 72 or more

; Machine 3. A run is one of the two masks from its fall to its release.
.program watch
other:
    jmp !x i0               ; released
    mov y, null             ; both wires, or the other one, without a release between
stuck:
    wait 1 gpio 26          ; the timeout of i0 can end this one too. Then Y is 0
    irq set 5
    set y, 1
public i0:
    wait 0 gpio 26          ; after 50 us of idle the timeout leaves for timeout
    set y, 1
    jmp pin p1
    set y, 2
.wrap_target
p1: mov isr, null
    in pins, 2
    mov x, isr
    jmp x!=y other
.wrap
public timeout:
    jmp !y stuck            ; 50 us of low are no idle
    wait 0 gpio 26
    irq clear 5
    set y, 16
l0: set x, 10
l1: jmp pin l2
    mov y, ~null            ; too short, or not A
    jmp i0
l2: jmp x-- l1
    jmp y-- l0
    irq set 4               ; 411 clocks after the fall. Machine 0 takes over
    jmp pin l3
    irq clear 4
    jmp i0
l3: set y, 1
    irq clear 4
    jmp pin p1
    irq set 5               ; it changed in the last moment: too short, or not A to its end
    jmp i0

; Machine 1. Y = count left | P | G | M, eight bits each. P is the byte that came last: only when another
; one follows it is payload. G is minus the sum of the payload, M is 255 minus the check of it.
.program main1
word:
    pull
    out x, 24
    jmp !x byte
    set pins, VERDICT
byte:
    out x, 8
    mov isr, x
    in null, 16             ; for machine 2: "jmp 0" and above it the byte
    wait 1 irq 6
    push
    mov osr, y
    out y, 8
    jmp y-- fits
    set pins, DRAIN         ; more than 33
fits:
    in y, 8
    in x, 8                 ; the new P
    out x, 8                ; the old one
    out y, 8
    jmp a2
a1: jmp y-- a2              ; G - P
a2: jmp x-- a1
    in y, 8
    mov x, ~y
    out y, 8
    mov osr, x
    out null, 24
    out x, 8
b1: jmp y-- b2              ; M - sum
b2: jmp x-- b1
    in y, 8
    mov y, isr
    jmp word

.program verdict
    mov osr, x
    out null, 8
    out x, 1
    jmp !x bad              ; not a good end
    mov osr, y
    out x, 3
    jmp !x two
    jmp bad                 ; count left is 32 or 33: fewer than two bytes
two:
    out null, 5
    out x, 8                ; P
    mov osr, ~osr
    out null, 8
    out y, 8                ; the check of everything before P
    jmp x!=y bad
    mov x, status           ; flag 5
    jmp !x good
bad:
    set x, 5                ; "mov y, y"
    mov isr, x
    set x, 2
    in x, 8
    jmp more
good:
    set x, 7                ; "set pins, CLOSE"
    mov isr, x
    in null, 8
    set x, CLOSE
more:
    in x, 5
    wait 1 irq 6
    push
    set pins, INIT

.program init               ; Y = 33 | 0 | 0 | 255
    set x, 1
    mov isr, x
    in x, 5
    in null, 16
    mov x, ~null
    in x, 8
    mov y, isr [4]
    nop [31]                ; until the wires have power
    irq set 7               ; only the first one matters: machine 3 begins to count
    set pins, MAIN1

.program drain              ; until reception is over
again:
    pull
    out x, 24
    jmp !x again
    set x, 0                ; bad
    set pins, VERDICT

; Machine 2. Y = M | G | address, as in machine 1, for the answer. The address (16 bits, bit 10 set:
; "write") goes down from 1022. Word 0 to 255 of the store is the answer to that byte.
.program main2
    out isr, 8              ; a word that is a byte comes here
    push
    pull
    in osr, 16
    out x, 8
    in y, 16
    push                    ; into the store
    jmp y-- d1
d1: mov osr, y
    in osr, 16
    out null, 16
    out y, 8
    jmp a2
a1: jmp y-- a2
a2: jmp x-- a1
    in y, 8
    mov x, ~y
    out y, 8
    mov osr, x
    out x, 8
b1: jmp y-- b2
b2: jmp x-- b1
    in y, 8
    mov y, isr
    irq set 6
    pull
    out exec, 16            ; a byte: "jmp 0". A good end: "set pins, CLOSE". Bad: "mov y, y"
    set pins, RESET

.program reset              ; X is not 0 on the way in
    jmp !x first            ; "jmp 0" leads here as well
    mov x, ~null
    in null, 1
    in x, 10
    in null, 13
    in x, 8
    mov y, isr
again:
    irq set 6
    set x, 0
    pull
    out exec, 16
    jmp again
first:
    set pins, MAIN2

.program close              ; the last byte was the check. Its place gets the check of the answer
    mov y, ~y
    jmp y-- n1
n1: mov y, ~y               ; back to the address of the last byte
    mov osr, y
    in osr, 16
    out null, 16
    out x, 8                ; G
    out y, 8                ; M
    mov osr, ~x
    jmp a2
a1: jmp y-- a2              ; M - G: take the last sum back
a2: jmp x-- a1
    out x, 8                ; and as many turns more as make 256 of them
c1: jmp c2
c2: jmp x-- c1
    mov osr, isr
    mov x, ~y
    in x, 8
    set x, 1
    in x, 8                 ; marks the last byte
    out null, 16
    in osr, 16
    push
    set pins, SEND

.program send
    set x, 2
    mov pindirs, x [13]     ; leader on B, 482 clocks
    mov osr, ~null
    out y, 16               ; one above the first address. The OSR is empty now, and the ISR is 0
    set x, 14
s1: jmp x-- s1 [30]
    jmp up
byte:
    mov isr, y
    push
    pull
    mov osr, ::osr
    out isr, 8              ; not zero: the last byte
    jmp bit
more:
    nop [22]
bit:
    out x, 1
    jmp !x is0
    jmp go
is0:
    set x, 2
go: mov pindirs, x          ; 112
    set x, 9
s2: jmp x-- s2 [10]
up: mov pindirs, null [31]  ; every gap is about 60
    jmp !osre more
    mov x, isr
    jmp y-- n2
n2: jmp !x byte [11]
    set x, 1 [12]
    mov pindirs, x          ; seal on A, 641
    set x, 19
s3: jmp x-- s3 [31]
    mov pindirs, null
    set pins, RESET
"""
PAGES = "main1 verdict init drain main2 reset close send".split()


def setup(desk):
    host, bus = desk.host, desk.host.bus
    names = "".join(".define %s %d\n" % (name.upper(), i) for i, name in enumerate(PAGES))
    p = assemble(names + SOURCE)
    host.store_write(0, [a ^ 90 for a in range(256)])
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    for sm, name in enumerate(("receive", "init", "reset", "watch")):
        host.load_program(p[name], sm)
    bus.write(R.PAD_IN_INV, 0b11)
    host.pin_match({0: 0, 1: 0})
    host.pin_match({0: 1, 1: 0}, second=True)

    receive = SMConfig.for_program(p["receive"]).set_jmp_pin(26).set_in_pins(1)
    receive.set_in_shift(False, True, 8).set_out_shift(True, False, 32).set_fifo_join("rx")
    receive.set_mov_status(False, 0).set_status_irq(4)
    receive.set_watchdog_ticks(p["receive"].public["late"], 508)
    check = SMConfig().set_set_pins(27, 5).set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    check.set_tx_link().set_mov_status(False, 0).set_status_irq(5)
    answer = SMConfig().set_set_pins(27, 5).set_out_pins(0, 2)
    answer.set_in_shift(True, False, 32).set_out_shift(True, False, 16).set_tx_link()
    for c in (check, answer):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    watch = SMConfig.for_program(p["watch"]).set_jmp_pin(30).set_in_pins(0).set_in_shift(False, False, 32)
    watch.set_watchdog_ticks(p["watch"].public["timeout"], 2394)
    host.sm_init(0, receive, p["receive"].public["hold"])
    host.sm_init(1, check)
    host.sm_init(2, answer)
    host.sm_init(3, watch, p["watch"].public["i0"])
    # Y of machine 0 is 7FFFFFFF, X of machine 2 is not 0, Y of machine 3 is not 0
    host.sm_exec(0, isa.encode_mov(isa.MOVD_OSR, 1, isa.SRC_NULL))
    host.sm_exec(0, isa.encode_out(isa.OUT_NULL, 1))
    host.sm_exec(0, isa.encode_mov(isa.MOVD_Y, 0, isa.SRC_OSR))
    host.sm_exec(0, isa.encode_jmp(0, p["receive"].public["hold"]))
    host.sm_exec(2, isa.encode_mov(isa.MOVD_X, 1, isa.SRC_NULL))
    host.sm_exec(2, isa.encode_jmp(0, 0))
    host.sm_exec(3, isa.encode_mov(isa.MOVD_Y, 1, isa.SRC_NULL))
    # The machines start some 50 clocks before the wires have power. Machine 3 waits for flag 7
    host.sm_exec(3, isa.encode_jmp(0, p["watch"].public["i0"]))
    host.sm_exec(3, isa.encode_wait(1, isa.WAIT_IRQ, 7))
    host.look_up(2, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass
