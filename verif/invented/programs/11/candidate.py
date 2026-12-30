"""Harbor Mint, answered by the chip alone. The processor does nothing after setup.

Machine 0  watch    finds the pause and the start and end of a leader, latches every rise of the wire
Machine 1  runs     measures every run after the leader and turns it into its k
Machine 2  bytes    (fresh, group, bound, tail, drain) checks the group code, makes bytes, judges the seal
Machine 3  answer   (the other programs) measures the leader, calculates the answer in the store while the
                    request arrives, and sends it

Machines 2 and 3 change pages of the store. All numbers of clocks are at 48 MHz. "N" is the length of a
run in clocks, from the first clock that sees the new level to the next such clock. A legal run k of a
frame with a leader of N clocks lasts at least lo(k) and at most lo(k) + 11 clocks here:

    leader N      step    k=1    k=2    k=3    k=4    k=12 (the seal)
    249 to 253      0      31     62     93    124    373 + m + m // 2, where m = N - 250, at most 14
    254 to 257      1      30     62     94    126      (249 counts as 250, 267 as 266)
    258 to 261      2      32     64     96    128
    262 to 267      3      31     64     97    130

The step is m // 4, and the first gap uses 30. REPORT.md says why these limits accept every legal run.

IRQ flags: 0 "a fall after a pause" (0 to 3), 1 "a rise" (0 to 2, latched), 2 "the next word, please"
(3 to 2, only for the last words), 3 always set, 4 to 7 the number m of this frame, bit 0 in flag 4.
While a leader is being measured flag 5 says "not a good leader yet".

The first half of the store: 0 to 63 what to send for two groups, 65 K of this frame, 126 and 127 the
sums of answer and request, 129 K between frames, 222 to 511 the answer, 512 and 768 two tables of
a*(a+1)//2. The second half holds the pages. K stands for the state: K = 0x8500 + (17 - s) % 256, and it
goes down by one per payload byte, which also makes it the address of the next answer byte.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

SOURCE = """
.program watch              ; machine 0
.wrap_target
low:
    wait 0 gpio 0           ; the timeout leaves from here, 957 or 958 clocks after the last edge
    wait 1 gpio 0
    irq set RISE [6]        ; so that every way to `low` ends 8 or 9 clocks after the last edge
    jmp low
public pause:
    jmp pin quiet
    jmp low                 ; it was the other wait: a wire that is stuck low
quiet:
    jmp pin quiet
    irq set ARM
    irq clear RISE
    wait 1 gpio 0 [4]
    mov isr, y              ; 264, the number of low runs in the longest body
    mov x, status           ; flag 5
    jmp x-- low             ; not a good leader
    push
.wrap

.program runs               ; machine 1
    jmp have                ; steps 0 to 3: 0, 1, 1 or 2 clocks more for every unit
    jmp have [1]
    jmp have [1]
    nop [2]
have:                       ; the wire is low while the OSR is not used up, high when it is
    jmp !osre lo [4]
    jmp pin h1 [9]          ; an edge before the window is an error
    jmp dead
lo: jmp pin dead [9]
    jmp pin dead
    wait 1 gpio 0           ; the window: 12 clocks, then the timeout goes to `late`
    mov x, ~x
    in x, 2                 ; a low sends k - 1, a high 4 - k
    out null, 32
    jmp y-- run [3]
    jmp dead                ; more than 33 bytes
public late:
    jmp x-- unit
    jmp !osre long
dead:
    in pins, 32             ; to machine 2: broken (a word that is not all ones)
.wrap_target
public idle:
    set x, 3
    pull
    out y, 32 [17]          ; the leader has ended: wait for the end of the gap
h1: jmp pin h2
    jmp dead
h2: wait 0 gpio 0
    in x, 2
    mov osr, null [5]
run:
    mov x, status           ; flag 6: steps 1 and 3 begin 2 clocks earlier
    jmp x-- r1
    nop [1]
r1: set x, 3
unit:
    mov pc, pins
long:                       ; low for more than 4 units
    in x, 32                ; to machine 2: all ones
.wrap

.program fresh              ; machine 2
.side_set 1 opt
    set x, 1        side 0  ; the CRC unit adds pairs of bits without carry. It starts at 0
    mov isr, x      side 1
    pull
    mov x, osr
    set y, 3
    jmp x!=y no
    mov osr, pins           ; a rise inside the gap?
    out x, 1
    mov osr, null
    jmp x-- no
    pull
    set pins, GROUP
no: set pins, DRAIN

.program group              ; machine 2
.side_set 1 opt
top:
    mov y, osr              ; v from the first low. The unit holds p, now p ^ v
    out null, 1
    out null, 1
    mov x, osr
    jmp x-- no              ; no k at all
    in y, 2
    pull                    ; the high of 4 - v units
    mov x, osr
    jmp x!=y no
    pull                    ; the low of 1 + (v ^ p) units makes the unit 0
    out null, 1
    out null, 1
    mov x, osr
    jmp x-- no
    jmp pin ok
no: set pins, DRAIN
ok: mov osr, y              ; the next p
    out null, 1
    out null, 1
    pull                    ; the high of 1 unit
    mov x, osr
    set y, 3
    jmp x!=y no
    mov osr, isr            ; a 1 above the bits of the byte: four groups?
    out null, 8
    mov x, osr
    jmp !x more
    set pins, BOUND
more:
    pull
    jmp top

.program bound              ; machine 2, after each byte: a byte is passed on when it is known what follows
.side_set 1 opt
    irq clear RISE
    pull
    mov y, osr
    out null, 2
    mov x, osr
    mov osr, y
    jmp x-- spec
    set x, T_BYTE
    in x, 5
    push
    set x, 1
    mov isr, x
    set pins, GROUP
spec:                       ; broken, or a low that may be the seal
    mov x, ~y
    jmp !x end
    wait 1 irq REQ
    set x, T_BAD
    in x, 5
    push
    set pins, FRESH
end:
    set x, T_LAST
    in x, 5
    push
    set pins, TAIL

.program tail               ; machine 2: was there a rise before the window of the seal, and one in it?
.side_set 1 opt
    mov osr, pins
    out null, 3
    out x, 1
a:  jmp x-- a
    out x, 1
b:  jmp x-- b [2]
    out x, 2
c:  jmp x-- c [3]
    set x, 12 [5]
d:  jmp x-- d [7]
    mov osr, pins
    out x, 1
    jmp x-- bad [7]
    nop [1]
    mov osr, pins
    out x, 1
    jmp !x bad
    wait 1 irq REQ
    set x, T_OK
    in x, 5
    push
    set pins, FRESH
bad:
    wait 1 irq REQ
    set x, T_BAD
    in x, 5
    push
    set pins, FRESH

.program drain              ; machine 2: skip a broken frame until machine 1 says that it is over
.side_set 1 opt
top:
    out null, 2
    mov x, osr
    jmp x-- bad
    pull
    jmp top
bad:
    wait 1 irq REQ
    set x, T_BAD
    in x, 5
    push
    set pins, FRESH

.program lead               ; machine 3: a low of 249 to 267 clocks
top:
    wait 1 irq ARM
    irq set 4
    irq set 5
    irq set 6
    irq set 7
    set x, 23
a:  jmp pin top [8]
    jmp x-- a
    jmp pin top
    set x, 7 [1]
m:  jmp pin up              ; every second clock
    jmp x-- m
    jmp pin last
    jmp top
last:
    set x, 0
up: in pins, 1              ; the wire two clocks ago says which of the two clocks it was
    irq clear 5             ; tells machine 0 that the leader is good
    mov osr, x
    out y, 1
    out x, 1
    jmp !x s6
    irq clear 6
s6: out x, 1
    jmp !x s7
    irq clear 7
s7: mov x, isr
    jmp !x s4 [15]
    irq clear 4
s4: jmp y-- s5
    irq set 5
s5: mov isr, null
    set pins, INIT

.program init               ; machine 3: both sums to 0 (as ~0), K for this frame
    mov x, ~null
    in x, 1
    in null, 3
    in x, 7
    in x, 16
    push
    in x, 1
    in null, 3
    in x, 6
    in null, 1
    in x, 16
    push
    set x, 1
    in x, 1
    in x, 7
    push
    pull
    in x, 1
    in x, 4
    in x, 6
    in osr, 16
    push
    set pins, WORD

.program word               ; machine 3: the next byte q. K down by one. Asks for the sum and q's term
    irq set REQ
    pull
    out pc, 5
    set pins, LAST          ; T_LAST
    irq clear REQ           ; T_BYTE
    set x, 1
    in x, 1
    in x, 6
    push
    mov y, osr
    mov x, ~null
    in x, 7
    push
    set x, 2
    in x, 2
    in y, 8
    push
    pull
    mov x, osr
    mov osr, y
    mov y, x
    jmp y-- n
n:  set x, 1
    in x, 1
    in x, 4
    in x, 6
    in y, 16
    push
    set pins, REPLY
    set pins, REPLY
    set pins, LEAD          ; T_BAD

.program reply              ; machine 3: ~y = K - q - 17 into the store. Asks for the other sum and term
    set x, 1
    in x, 1
    in y, 10
    out x, 4                ; the low half of q ...
a:  jmp y-- b
b:  jmp x-- a
    out x, 4                ; ... and the high half, taken from bits 4 and up
    mov osr, y
    in osr, 4
    out null, 4
    mov y, osr
c:  jmp y-- d
d:  jmp x-- c
    in y, 12
    mov osr, isr
    push
    in x, 6
    in null, 1
    push
    set x, 3
    in x, 2
    in osr, 4
    out null, 12
    in osr, 4
    push
    set pins, SUMS

.program sums               ; machine 3: take a term from each sum, the same way, first the request's
top:
    pull
    out null, 12
    mov y, osr
    pull
    out x, 4
a:  jmp y-- b
b:  jmp x-- a
    in x, 1
    in null, 3
    in x, 6
    in osr, 1
    out null, 1
    out x, 4
    mov osr, y
    in osr, 4
    out null, 4
    mov y, osr
c:  jmp y-- d
d:  jmp x-- c
    in y, 12
    push
    mov x, status
    jmp !x top
    set pins, WORD

.program last               ; machine 3: is this byte the check, and was there a payload?
    irq clear REQ
    out y, 8
    mov x, ~null
    in x, 7
    push
    pull
    out null, 12
    mov osr, ~osr
    out x, 8
    jmp x!=y no
    set x, 1
    in x, 1
    in x, 7
    push
    in x, 1
    in x, 6
    push
    pull
    mov x, osr
    pull
    mov y, osr
    jmp x!=y yes
no: set pins, SKIP
yes:
    set pins, CLOSE

.program skip               ; machine 3: no answer, whatever machine 2 says about the seal
    irq set REQ
    pull
    set pins, LEAD

.program close              ; machine 3: the check of the answer and an end mark. Y is K. Then the verdict
    mov x, ~null
    in x, 6
    in null, 1
    push
    jmp y-- a
a:  set x, 1
    in x, 1
    in y, 10
    pull
    in osr, 16
    push
    jmp y-- b
b:  in x, 1
    in y, 10
    in null, 16
    push
    irq set REQ
    pull
    out pc, 5
    jmp a
    jmp a
    jmp a
    jmp a
    jmp a
    jmp a
    jmp a
    jmp a
    jmp a
    jmp a
    jmp a
    set pins, LEAD
    set pins, START

.program start              ; machine 3: keep the state. Y is where the answer begins
    set x, 1
    in x, 1
    in x, 7
    push
    in x, 1
    in x, 6
    push
    pull
    out y, 16
    jmp y-- a
a:  pull
    in x, 1
    in x, 3
    in x, 7
    set x, 16
    in x, 5
    set x, 5
    in x, 3
    in osr, 8
    push
    set pins, LEADER

.program leader             ; machine 3: at least 8.9 us after the request
    set x, 3
    mov isr, x              ; p = 0, inverted like the answer in the store
    out null, 32 [7]
    mov pindirs, ~null      ; the leader: 288 clocks, so U = 666. A unit is 32 clocks
    set x, 10 [10]
a:  jmp x-- a [15]
    set pins, SEND

.program send               ; machine 3: a run of k lasts 32 * k + 3 to 32 * k + 6 clocks
high:
    mov pindirs, null
    jmp !osre h1
    mov x, status           ; the last high of two groups: is the word for the next two here already?
    jmp !x half
    mov x, isr
    mov isr, y
    push
    jmp y-- n
n:  pull
    in x, 2
    in osr, 4
    push
    in osr, 2
    out null, 11
    out x, 1                ; 0 only in the end mark
    jmp !x end [14]
    in osr, 4
    push
    in osr, 2
    pull
    jmp down
half:
    pull [31]
down:
    out null, 18
l1: mov pindirs, ~null
    out x, 2
l2: jmp x-- l2 [31]
    jmp high
h1: out x, 2
h2: jmp x-- h2 [31]
    jmp l1
end:
    mov pindirs, ~null
    set pins, SEAL

.program seal               ; machine 3: 386 clocks
    set x, 16 [12]
a:  jmp x-- a [15]
    mov pindirs, null
    pull
    mov isr, null
    set pins, LEAD
"""

NAMES = dict(ARM=0, RISE=1, REQ=2, T_LAST=3, T_BYTE=4, T_BAD=30, T_OK=31)
PAGES = dict(FRESH=0, GROUP=1, BOUND=2, DRAIN=3, LEAD=4, INIT=5, WORD=6, REPLY=7, SUMS=8, LAST=9, SKIP=10,
             CLOSE=11, START=12, LEADER=13, SEND=14, SEAL=15, TAIL=16)
LOWS = 2 * 4 * 33           # low runs in the longest body


def tables():
    """The first half of the store."""
    words = [0] * 1024
    # By ~p and two inverted digits: seven runs, two bits each, k - 1. The eighth is always 1 unit.
    for i in range(64):
        p, a, b = ~(i >> 4) & 3, ~(i >> 2) & 3, ~i & 3
        words[i] = (a | 3 - a << 2 | (a ^ p) << 4 | b << 8 | 3 - b << 10 | (b ^ a) << 12) << 2
    # a*(a+1)//2 - 16, low half first, and a bit that names the sum. Taking away a number by halves
    # takes 17 more, and the check wants 1 more per byte.
    for i in range(256):
        for base, a, own in ((512, i, 1), (768, 255 - i, 0)):
            t = (a * (a + 1) // 2 - 16) % 256
            words[base + i] = t & 15 | own << 4 | t >> 4 << 5
    words[129] = 0x8500 | (17 - 37) % 256
    return words


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define public %s %d\n" % item for item in {**NAMES, **PAGES}.items()) + SOURCE)
    host.store_write(0, tables())
    host.store_banks(host=1, pages=1)
    for name, page in PAGES.items():
        host.store_page(page, p[name.lower()])
    host.load_program(p["watch"], 0)
    host.load_program(p["runs"], 1)
    host.load_program(p["fresh"], 2)
    host.load_program(p["lead"], 3)
    host.pio_compat(outputs=False, input_stage=True)
    host.pin_match({0: 1}, second=True)
    host.crc_config(0, 2, 1)
    host.crc_config(1, 2, 1)
    host.crc_route(1 << 2)
    bus.write(R.IRQ_FORCE, 1 << 3)

    watch = SMConfig.for_program(p["watch"]).set_jmp_pin(0)
    watch.set_mov_status(False, 0).set_status_irq(5)
    watch.set_watchdog_ticks(p["watch"].symbols["pause"], 949)
    runs = SMConfig.for_program(p["runs"]).set_in_pins(22).set_jmp_pin(0).set_tx_link()
    runs.set_in_shift(False, True, 2).set_mov_status(False, 0).set_status_irq(6)
    runs.set_watchdog_ticks(p["runs"].symbols["late"], 12)
    group = SMConfig().set_in_pins(17).set_sideset(2, True).set_sideset_pins(24).set_set_pins(27, 5).set_jmp_pin(28).set_tx_link().set_crc()
    group.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    count = SMConfig().set_in_pins(30).set_jmp_pin(0).set_set_pins(27, 5).set_out_pins(0, 1).set_tx_link()
    count.set_in_shift(False, False, 32).set_out_shift(True, False, 32).set_mov_status(False, 1)
    for c in (group, count):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(0, watch)
    host.put(0, LOWS)
    host.sm_exec(0, isa.encode_pull())
    host.sm_exec(0, isa.encode_mov(isa.MOVD_Y, 0, isa.SRC_OSR))
    host.sm_exec(0, isa.encode_jmp(0, 0))
    host.sm_init(1, runs, p["runs"].symbols["idle"])
    host.sm_init(2, group)
    host.sm_init(3, count)
    host.look_up(3, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass
