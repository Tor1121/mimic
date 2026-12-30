"""Program 02, Sandglass: the chip answers alone. The processor does nothing after setup.

Machine 0  highs    measures the leader and every high, makes bits and sixteen-bit words of pairs
Machine 1  bytes    checks the range of the leader, unpacks bytes, keeps the running difference
Machine 2  answer   keeps the bytes in the store, checks, calculates and sends the answer
Machine 3  lows     measures the leader and every low, the seal, and the 50 us of idle

Every limit follows the leader of the frame: machines 0 and 3 each count it (Y, one count for two
clocks) and make k * U out of Y. All numbers of clocks are at 48 MHz. T is the time since the first
clock on which a program can see the edge. Every pin has the same delay to there, so it cancels.

Input pin 26 is "A and B are high" (mask 0), input pin 30 is "A is low and B is high" (mask 1).
Flags: 0 "idle long enough" (3 to 0), 4 "the seal was right" (3 to 0), 5 "a frame has begun" (0 to 1),
6 "the next word, please" (2 to 1).

Words from machine 0 to machine 1:
  a byte    0000 and eight pairs "v 1". The first word of a frame is only the pair of the gap: 1
  the end   0 after a right seal and whole bytes. Bits that are left over make bits 31 to 18 not zero
  over      all ones. It is the last word of every frame, good or bad
Words from machine 1 to machine 2: a byte; 0x100 + difference (the end); all ones (forget it).
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

SOURCE = """
.program lows               ; machine 3. JMP PIN is pin 26. It never changes its page
good:
    irq set 4               ; a right seal has ended
idle:
    wait 0 gpio 26          ; the timeout leaves from here for "armed"
.wrap_target
dead:                       ; wait for the next high
    jmp pin idle        [1]
    jmp dead
public armed:               ; 2397 to 2400 clocks after the last rise, whatever came before
    irq set 0
a1: jmp pin a1
    mov x, isr              ; X_START
c:  jmp pin rise            ; T = 3, 5, 7 ...
    jmp x-- c
    jmp c                   ; once, when X was 0
rise:
    mov y, ~x               ; Y = ceil((L - 27) / 2)
high:
    mov osr, y
    out null, 3
    wait 0 gpio 26          ; the same timeout
    mov x, osr
l:  jmp pin dead            ; low for 2 + 2 (Y // 8) or less: shorter than U
    jmp x-- l
    set x, 8
m:  jmp pin high            ; to 19 clocks more: right
    jmp x-- m
    mov x, y                ; longer than U + 300: it must be the seal
n:  jmp pin dead
    jmp x-- n
    mov osr, y
    out x, 2
public wake:
q:  jmp x-- q
    mov x, osr
    set y, 11           [4]
o:  jmp pin dead            ; until 12 U
    jmp x-- o           [1]
p:  jmp pin good            ; and 300 ns more
    jmp y-- p
.wrap

.program start              ; machine 0, page 0. JMP PIN is pin 30
    mov x, ~null
    in x, 32                ; "over"
public begin:
    in null, 14             ; the gap after the leader completes this word
again:
    wait 1 gpio 30      [3]
    mov osr, pins           ; T = 4. Bit 18 is pin 16, flag 0: it is there when a legal frame begins
    out null, 18
    out x, 1
    jmp !x no
    set x, COUNT0
    mov x, ~x
    irq clear 0
    irq clear 4
    irq set 5
    set pins, HIGHS         ; the leader is low for another 300 clocks
no: wait 0 gpio 30          ; this low came too early
    jmp again

.program highs              ; machine 0, page 1
c:  jmp pin c2
    jmp rise
c2: jmp x-- c
rise:
    mov y, ~x           [5] ; Y = ceil((L - 71) / 2)
high:
    mov osr, y              ; T = 8 (8 or 9 after the leader)
    out null, 2
    out x, 10           [4]
b:  jmp pin dead            ; high for 15 + 2 (Y // 4) or less: shorter than 2 U
    jmp x-- b
    set x, 8
d:  jmp pin two             ; to 19 clocks more: v = 0
    jmp x-- d
    mov osr, y              ; longer than 2 U + 300: it must be 5 U
    out x, 2
g:  jmp x-- g
    out x, 10           [1]
e:  jmp pin dead
    jmp x-- e           [1]
    set x, 8
f:  jmp pin five            ; and 300 ns more: v = 1
    jmp x-- f
dead:
    set pins, START
five:
    in pins, 1              ; pin 30 is 1 now, and pin 31 is always 0
    in pins, 1
    jmp low
two:
    in pins, 2
low:
    wait 0 gpio 30      [5]
    mov x, status           ; the seal?
    jmp !x high
    in null, 18             ; "the end"
    jmp dead

.program leader             ; machine 1, page 2. JMP PIN is pin 26
    wait 1 irq 5            ; T = 13
    set x, 30          [15]
a:  jmp pin no              ; low for 420 or less
    jmp x-- a           [11]
    set x, 8
b:  jmp pin good            ; to 450
    jmp x-- b
no: set pins, FAIL
good:
    set pins, GAP

.program gap                ; machine 1, page 3
    pull
    out x, 14
    jmp !x ok
    out x, 1
    jmp !x f
    set pins, OVER
ok: out x, 18
    jmp x-- g1
f:  set pins, FAIL          ; no bit, or the gap was 5 U long
g1: jmp !x g2
    jmp f
g2: set pins, CHECK

.program check              ; machine 1, page 4: the check byte. Y = c
    pull
    out x, 14
    jmp !x ok
    out x, 1
    jmp !x f
    set pins, OVER
ok: out x, 2
    mov isr, null
dig:
    out x, 1
    in x, 1
    out x, 1
    jmp !x f                ; the end came too early
    jmp !osre dig
    mov y, isr
    wait 1 irq 6
    push
    set pins, FIRST
f:  set pins, FAIL

.program first              ; machine 1, page 5: x[0]. Y = c - 2 x[0]
    pull
    out x, 14
    jmp !x ok
    out x, 1
    jmp !x f
    set pins, OVER
ok: out x, 2
    mov isr, null
dig:
    out x, 1
    in x, 1
    out x, 1
    jmp !x f
    jmp !osre dig
    mov x, isr
    wait 1 irq 6
    push
    in x, 7
    in null, 1
    mov x, isr
    jmp s2
s1: jmp y-- s2
s2: jmp x-- s1
    set pins, OTHERS
f:  set pins, FAIL

.program others             ; machine 1, page 6: Y = c - x[0] - sum(x)
again:
    pull
    out x, 14
    jmp !x ok
    out x, 1
    jmp !x f
    set pins, OVER
f:  set pins, FAIL
ok: out x, 2
    mov isr, null
dig:
    out x, 1
    in x, 1
    out x, 1
    jmp !x end
    jmp !osre dig
    mov x, isr
    wait 1 irq 6
    push
    jmp s2
s1: jmp y-- s2
s2: jmp x-- s1
    jmp again
end:
    set x, 1
    mov isr, x
    in y, 8
    wait 1 irq 6
    push
    pull                    ; "over" follows
    set pins, LEADER

.program fail               ; machine 1, page 7: drop everything up to "over"
again:
    pull
    out null, 14
    out x, 1
    jmp !x again
    mov isr, ~null
    wait 1 irq 6
    push
    set pins, LEADER

.program over               ; machine 1, page 8
    mov isr, ~null
    wait 1 irq 6
    push
    set pins, LEADER

.program head               ; machine 2, page 9: the check byte
again:
    mov isr, null
    irq set 6
    pull
    out x, 23
    jmp !x ok
    jmp again
ok: out null, 1
    out y, 8
    mov y, ~y
    set pins, BODY1

.program body1              ; machine 2, page 10: x[0]. It goes to address 1022
    irq set 6
    pull
    out x, 23
    jmp !x ok
    set pins, HEAD
ok: out null, 1
    out x, 8
    mov isr, ~null          ; bit 26: write
    in null, 9
    in x, 8
    push
    in x, 7
    in null, 1
    mov x, isr
    jmp s2
s1: jmp y-- s2
s2: jmp x-- s1              ; Y = ~(c + 2 x[0])
    mov isr, null
    set x, 3                ; write, address 512
    in x, 2
    in null, 17
    in y, 8
    push
    mov y, ~null
    jmp y-- r
r:  set pins, BODY          ; Y = ~n: byte n is at address 1023 - n

.program body               ; machine 2, page 11: the other bytes
again:
    irq set 6
    pull
    out x, 23
    jmp !x ok
    set pins, HEAD
ok: out x, 1
    jmp !x data
    set pins, VERIFY
data:
    set x, 31
    mov x, ~x
    jmp x-- e
e:  jmp x!=y room
    set pins, FULL          ; this is byte 33
room:
    jmp y-- g
g:  mov isr, ~null
    in y, 10
    in null, 8
    out x, 8
    in x, 8
    push
    jmp again

.program full               ; machine 2, page 12
again:
    irq set 6
    pull
    out x, 24
    jmp !x again
    set pins, HEAD

.program verify             ; machine 2, page 13: is the difference 3 x[-1]?
    out x, 8
    in y, 10
    push
    pull
    out null, 8
    out isr, 8
    push                    ; the table at x[-1]
    pull
    mov isr, y
    out null, 8
    out y, 8
    jmp x!=y bad
    mov y, isr
    mov isr, null
    set pins, CALC
bad:
    set pins, HEAD

.program calc               ; machine 2, page 14: Y = 255 - the check byte of the answer
    set x, 1
    in x, 1
    in null, 9
    push                    ; address 512
    pull
    out null, 8
    out x, 8
    mov isr, y
    mov y, x
    mov x, ~isr
    jmp n2
n1: jmp y-- n2
n2: jmp x-- n1              ; ~(c + 2 x[0] + n)
    mov y, ~y
    mov x, isr
    mov isr, null
    in x, 10
    push
    pull
    out null, 8
    out isr, 8
    push
    pull
    mov isr, x
    out x, 8                ; 2 x[-1] - 3
    jmp h2
h1: jmp y-- h2
h2: jmp x-- h1
    set pins, TAIL

.program tail               ; machine 2, page 15: keep it behind the last byte, and wait
    mov x, isr
    jmp x-- w
w:  mov isr, ~null
    in x, 10
    in null, 8
    in y, 8
    push
    mov y, ~x
    jmp y-- v
v:  set x, DELAY            ; Y = n
g:  jmp x-- g           [15]
    set pins, SEND

.program send               ; machine 2, page 16. The leader is 490 clocks, so U is 1134
    mov pindirs, ~null [31]
    set x, 13           [9]
a:  jmp x-- a          [31]
    mov pindirs, null  [31] ; the gap, 116
    nop                [31]
    nop                [31]
byte:                       ; 19 clocks from here to "bit"
    mov x, ~y
    jmp x-- b1
b1: in x, 10
    push
    pull
    mov osr, ~osr
    out null, 8
    jmp bit             [9]
more:
    nop                [18]
bit:
    mov pindirs, ~null [31] ; k = 1: 61
    nop                [28]
    mov pindirs, null  [31] ; k = 2: 116
    out x, 1           [31]
    jmp !x short       [31]
    set x, 4            [2] ; k = 5: 279
o:  jmp x-- o          [31]
short:
    jmp !osre more
    jmp y-- byte
    nop                [17]
    mov pindirs, ~null [31] ; k = 12: 660
    set x, 18          [19]
s:  jmp x-- s          [31]
    mov pindirs, null
    set pins, HEAD
"""
PAGES = ("start highs leader gap check first others fail over "
         "head body1 body full verify calc tail send").split()
NAMES = dict({name.upper(): page for page, name in enumerate(PAGES)}, COUNT0=21, DELAY=1)
X_START = 11
WAKE = 3            # clocks to wait before the first idle time, on top of what the way there takes
IDLE = 2395         # clocks of the timeout. The ways to it take the other 2 to 5


def table():
    """Addresses 0 to 255: 2b - 3 and 3b, both modulo 256."""
    return [(2 * b - 3) % 256 << 8 | 3 * b % 256 for b in range(256)]


def setup(desk):
    host = desk.host
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    host.store_write(0, table())
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    for sm, name in enumerate(("start", "leader", "head", "lows")):
        host.load_program(p[name], sm)
    host.pin_match({0: 1, 1: 1})
    host.pin_match({0: 0, 1: 1}, second=True)

    highs = SMConfig().set_jmp_pin(30).set_in_pins(30).set_set_pins(27, 5)
    highs.set_in_shift(False, True, 16).set_out_shift(True, False, 32)
    highs.set_mov_status(False, 0).set_status_irq(4)
    data = SMConfig().set_jmp_pin(26).set_set_pins(27, 5).set_tx_link()
    data.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    answer = SMConfig().set_set_pins(27, 5).set_out_pins(1, 1).set_tx_link()
    answer.set_in_shift(False, False, 32).set_out_shift(False, False, 16)
    for c in (highs, data, answer):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    lows = SMConfig.for_program(p["lows"]).set_jmp_pin(26)
    lows.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    lows.set_watchdog_ticks(p["lows"].public["armed"], IDLE)
    host.sm_init(0, highs, p["start"].public["begin"])
    host.sm_init(1, data)
    host.sm_init(2, answer)
    host.sm_init(3, lows)
    host.put(3, X_START)
    host.sm_exec(3, isa.encode_pull())
    host.sm_exec(3, isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_OSR))
    # The machines start 38 clocks before the wires have power: machine 3 waits for them.
    host.sm_exec(3, isa.encode_set(isa.SET_X, WAKE))
    host.sm_exec(3, isa.encode_jmp(isa.JMP_ALWAYS, p["lows"].public["wake"]) | 31 << 8)
    host.look_up(2, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass
