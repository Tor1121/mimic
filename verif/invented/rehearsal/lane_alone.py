"""Practice Lane, answered by the chip alone. The processor does nothing after setup.

Machine 0  body     measures every low and high after the leader, makes bytes
Machine 1  check    measures the leader, unpacks the bytes, adds them up, gives the verdict
Machine 2  answer   calculates the answer in the store while the request arrives, then sends it
Machine 3  pause    finds 48 us of high

Machines 1 and 2 have more program than 32 words: they change pages of the store.
All numbers of clocks are at 48 MHz. "Low for N" means N samples of the wire were low.

Written by a fresh AI session from the sheet, BRIEF.md and the repository, without
lane.py and without the hidden tests. It was the rehearsal of the instructions.
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

# Machines 1 and 2 never wrap (their wrap is 31 to 0), so every page ends with a jump or a page change.
# Flags: 4 "the leader was good" (1 to 0), 5 "a fall after a pause" (3 to 1),
# 6 "the next word, please" (2 to 1), 7 is always set.
SOURCE = """
.program body               ; machine 0. OSR is not used. ISR holds the digits of an unfinished byte
dead:
    in pins, 32             ; the word OVER: its bit 31 is flag 7
public hold:
    mov x, status           ; until the leader was good
    jmp !x hold
.wrap_target
    set y, 7                ; 7 less the pulses after the first: 1dd, or 0dd when there were too many
low:                        ; l1 looks first 6 clocks after the fall, or 7 after a burst, or 6 to 8 after the leader
    set x, 19
l1: jmp pin dead            ; low for 44 or less
    jmp x-- l1
    wait 1 gpio 0           ; the timeout leaves for late at 63
    set x, 21
h1: jmp pin h2
    jmp dead                ; high for 44 or less
h2: jmp x-- h1
    wait 0 gpio 0           ; the same timeout
    jmp y-- low [3]
public late:
    jmp !x dead             ; the end was too long
    jmp pin gap
    set x, 29               ; longer than a pulse: it must be the end
f1: jmp pin dead            ; low for 241 or less
    jmp x-- f1 [4]
    set x, 0
    wait 1 gpio 0           ; to 265
    in y, 20                ; the word END: 7 if nothing was unfinished
    jmp dead
gap:                        ; longer than a pause between pulses: it must be the end of a burst
    set x, 27 [2]
e1: jmp pin e2
    jmp dead                ; high for 150 or less
e2: jmp x-- e1 [1]
    set x, 10
e3: jmp pin e4              ; to 174
    in y, 3 [2]             ; a digit. The fourth one sends the byte
.wrap
e4: jmp x-- e3
    jmp dead

.program pause              ; machine 3
public start:                ; the machines start 38 clocks before the wires have power, and a level
    set x, 8 [3]            ; is seen 2 clocks late: so begin to wait after 40
s1: jmp x-- s1 [3]
again:
    wait 1 gpio 0
    wait 0 gpio 0           ; the timeout leaves from here, and from a wire that is stuck low
    jmp again
public timeout:
    jmp pin quiet
    jmp again
quiet:
    jmp pin quiet
    irq set 5
    jmp again

.program leader             ; machine 1, page 0
again:
    wait 1 irq 5            ; 2 clocks after the fall
    set x, 28
a:  jmp pin again
    jmp x-- a [10]
    jmp pin again           ; low for 352 or less
    set x, 11
b:  jmp pin rise
    jmp x-- b               ; to 376
    jmp again
rise:
    set x, 31 [1]
c:  jmp pin d
    jmp again               ; high for 96 or less
d:  jmp x-- c [1]
    set x, 7
e:  jmp pin f               ; to 114
    irq set 4 [3]
    irq clear 4
    mov isr, null
    set pins, COUNT
f:  jmp x-- e
    jmp again

.program count              ; machine 1, page 1: the first byte
word:
    pull
    out x, 1
    jmp !x more
over:
    mov isr, ~null          ; to machine 2: this message is nothing
    wait 1 irq 6
    push
    set pins, LEADER
more:
    out x, 19
    jmp !x dig
    jmp word                ; END in the middle of a byte. OVER follows
dig:
    out x, 1
    jmp !x drain            ; more than four pulses, or END too early
    out x, 2
    in x, 2
    jmp !osre dig
    mov x, isr
    wait 1 irq 6
    push
    mov y, x                ; 255 - n
    set pins, SUM
drain:
    pull
    out x, 1
    jmp !x drain
    jmp over

.program sum                ; machine 1, page 2: the other bytes
word:
    pull
    out x, 1
    jmp !x more
    mov isr, ~null
    wait 1 irq 6
    push
    set pins, LEADER
more:
    out x, 19
    jmp !x dig
    jmp word
dig:
    out x, 1
    jmp !x odd
    out x, 2
    in x, 2
    jmp !osre dig
    mov x, isr              ; 255 - b
    wait 1 irq 6
    push
s1: jmp y-- s2              ; Y - (256 - b)
s2: jmp x-- s1
    jmp word
odd:
    set pins, VERDICT

.program verdict            ; machine 1, page 3
    out x, 11               ; what is left of END is 7
    mov isr, y
    set y, 7
    jmp x!=y drain
    pull
    out x, 1
    jmp !x drain            ; and OVER is the word after END
    mov osr, isr
    out null, 24
    out x, 8
    set y, 21
    mov isr, y
    set y, 4
    in y, 3
    mov y, isr              ; 172
    jmp x!=y over
    mov isr, ~null          ; to machine 2: answer
    in null, 8
    jmp tell
drain:
    pull
    out x, 1
    jmp !x drain
over:
    mov isr, ~null
tell:
    wait 1 irq 6
    push
    set pins, LEADER

.program first              ; machine 2, page 4: keep the count
again:
    irq set 6
    pull
    out x, 24
    jmp !x f1
    jmp again               ; OVER
f1: set x, 24               ; 11000: write, addresses 512 to 575
    mov isr, x
    in null, 14             ; address 512, high byte zero
    out x, 8
    in x, 8
    push
    mov y, ~null            ; Y = ~(number of the byte)
    jmp y-- f2
f2: set pins, REST

.program rest               ; machine 2, page 5: byte j of the request, its answer into the store
    irq set 6
    pull
    out x, 24
    jmp !x r1
    set pins, FIRST         ; OVER, or the end came too early
r1: out isr, 8
    push
    pull                    ; 5b - 3
    mov x, ~y               ; j
    mov isr, y
    mov y, ~osr
t0: jmp y-- t1              ; 3(j + 1) up, as the complement counts down
t1: jmp y-- t2
t2: jmp y-- t3
t3: jmp x-- t0
    mov osr, ~isr
    set x, 24
    mov isr, x
    in osr, 6
    in null, 8
    in y, 8
    push
    mov y, ~osr
    set pins, LAST

.program last               ; machine 2, page 6: was that the check?
    set x, 8
    mov isr, x
    in null, 6
    push
    pull                    ; 255 - n
    set x, 1
    mov isr, x
    in osr, 8
    push
    pull                    ; n + 1, or 0 if n is not legal
    out x, 16
    mov y, ~y
    jmp x!=y other
    set pins, CLOSE
other:
    mov y, ~y
    jmp y-- o1
o1: set pins, REST

.program close              ; machine 2, page 7: make the last byte the check of the answer
    set x, 8                ; Y = n + 1
    mov isr, x
    in y, 6
    push
    pull
    mov x, osr
    mov isr, y
    push
    pull                    ; what to add for this n, less 5
    mov isr, y
    mov y, x
    out x, 6
p1: jmp y-- p2
p2: jmp y-- p3
p3: jmp y-- p4
p4: jmp y-- p5
p5: jmp x-- p1
    out x, 2
q1: jmp y-- q2
q2: jmp x-- q1
    mov osr, isr
    set x, 24
    mov isr, x
    in osr, 6
    in x, 8                 ; a high byte that is not zero: the last one
    in y, 8
    push
    set pins, READY

.program ready              ; machine 2, page 8: the verdict
    irq set 6
    pull
    out x, 24
    jmp !x extra
    out x, 8
    jmp !x go
    set pins, FIRST
extra:                      ; more bytes than the count says
    irq set 6
    pull
    out x, 24
    jmp !x extra
    set pins, FIRST
go: set x, DELAY
g1: jmp x-- g1 [15]
    set pins, SEND

.program send               ; machine 2, page 9
    mov pindirs, ~null [31] ; leader, 433 clocks
    set x, 24
a:  jmp x-- a [15]
    mov pindirs, null [31]  ; 105
    mov y, ~null [31]
    nop [28]
byte:
    set x, 8
    mov isr, x
    mov x, ~y
    in x, 6
    push
    pull
    out isr, 8              ; not zero: the last byte
    mov osr, ~osr
dig:
    out x, 2
pulse:
    mov pindirs, ~null [31] ; 55
    nop [22]
    mov pindirs, null [31]  ; 55
    nop [21]
    jmp x-- pulse
    set x, 5                ; 154, or 156 before the end, or 168 before another byte
b:  jmp x-- b [15]
    jmp !osre dig
    mov x, isr
    jmp y-- n
n:  jmp !x byte
    mov pindirs, ~null [31] ; end, 257
    set x, 6
e:  jmp x-- e [31]
    mov pindirs, null
    set pins, FIRST
"""
PAGES = "leader count sum verdict first rest last close ready send".split()
NAMES = dict(LEADER=0, COUNT=1, SUM=2, VERDICT=3, FIRST=4, REST=5, LAST=6, CLOSE=7, READY=8, SEND=9,
             DELAY=20)


def table():
    """512 words of the store. 0: indexed by 255 - b. 256: by 255 - n. The answer gets 64 words after them."""
    low = [(5 * (255 - a) - 3) % 256 for a in range(256)]
    high, last = [0] * 256, [0] * 256
    for n in range(1, 33):
        # check' = 5 * check + 3 * (n + 1) + more, for a request whose check is right
        more = 180 + n - 5 * (173 + n) - 3 * n * (n + 1) // 2 - 3 * (n + 1)
        high[n + 1] = (more - 5) % 256
        last[255 - n] = n + 1
    return [h << 8 | v for h, v in zip(high, low)] + last


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    host.store_write(0, table())
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    host.load_program(p["body"], 0)
    host.load_program(p["leader"], 1)
    host.load_program(p["first"], 2)
    host.load_program(p["pause"], 3)
    bus.write(R.IRQ_FORCE, 1 << 7)

    body = SMConfig.for_program(p["body"]).set_jmp_pin(0).set_in_pins(24).set_in_shift(False, True, 12)
    body.set_mov_status(False, 0).set_status_irq(4).set_watchdog_ticks(p["body"].public["late"], 18)
    check = SMConfig().set_jmp_pin(0).set_set_pins(27, 5).set_in_shift(False, False, 32)
    check.set_out_shift(False, False, 32).set_tx_link()
    answer = SMConfig().set_set_pins(27, 5).set_out_pins(0, 1).set_in_shift(False, False, 32)
    answer.set_out_shift(False, False, 8).set_tx_link()
    for c in (check, answer):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    pause = SMConfig().set_jmp_pin(0).set_watchdog_ticks(p["pause"].public["timeout"], 2300)
    host.sm_init(0, body, p["body"].public["hold"])
    host.sm_init(1, check)
    host.sm_init(2, answer)
    host.sm_init(3, pause, p["pause"].public["start"])
    host.look_up(2, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass
