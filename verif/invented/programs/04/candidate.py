"""Dewpath, answered by the chip alone. The processor does nothing after setup.

Machine 0  wire     measures every run, and 50 us of high. Sends the length of each run, in units
Machine 1  parse    checks leader and gap, turns runs into bytes, finds the end of the frame
Machine 2  sums     adds up the nibbles while the bytes arrive, then both check bytes
Machine 3  answer   keeps the answer in the store, compares the check, sends

The queues between the machines are linked inside the chip. Machines 2 and 3 have more
program than 32 words: they change pages of the store. Machine 3 also reads tables and
writes the answer in the store. All clocks are at 48 MHz, "low for N" means that N samples of the
wire were low.

A group of the sheet is low 1 + (v & 1), high 1 + (v >> 1), low end first. So the runs of a
byte are simply its bits, lowest first, low and high in turn: one unit for 0, two for 1. In
the queues a bit is inverted: 1 for one unit.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

# One unit is 1100 to 1400 ns, 52.8 to 67.2 clocks, and each further one 52.8 more.
# Machine 0 lets a low of k units end after 50 + 53 (k - 1) to 68 + 53 (k - 1) samples, a high one
# after 49 + 53 (k - 1). Any other edge ends the frame. The end is seen by `wait`, so exactly; if none
# comes in 18 clocks, the watchdog leaves for `late`. Then the queue gets 18 - k in five bits for a low,
# 10 - k in six bits for a high.
#
# After a high of 10 units, or a wrong edge, the same machine goes on to count the pause from the last
# rise: 26 rounds of 92 clocks. `w` runs from clock 2401 of the high on (50000 ns are 2400), and the
# last look before it is at 2397. So `w` may see the fall late, by as much as the rise was seen late
# (2 clocks at most). For that a message after a pause is taken to begin one clock earlier.
# Between two looks at the wire are never more than 11 clocks where a spike could hide: 250 ns are 12.
#
# After the pause and the fall the queue gets the word NEW, 00011111. No run makes these eight bits.
SOURCE = """
.program wire               ; machine 0. OSR = 31
hi: jmp x-- da              ; no: a low that ended one clock too late
    jmp y-- hu
    set y, 19               ; high for 10 units: 20 of the 26 rounds are left
    jmp pin d1 [9]          ; if it fell just now, go on: machine 1 will refuse what comes
.wrap_target
low:
    set y, 17
    set x, 21
    jmp l1 [1]
lu: set x, 15
l1: jmp pin da              ; a rise at the wrong time
    jmp x-- l1
    wait 1 gpio 0
    in y, 5
    set y, 9 [16]
hu: set x, 14
h1: jmp pin h2
    jmp d0                  ; a fall at the wrong time
h2: jmp x-- h1
    set x, 0                ; for `hi`: this is a high
    wait 0 gpio 0
    in y, 6
    jmp low
public late:
    jmp pin hi
    jmp y-- lu
da: set y, 25 [6]           ; count the pause
d1: set x, 29
public d2:
    jmp pin d3
d0: jmp pin da
    jmp d0
d3: jmp x-- d2 [1]
    jmp y-- d1
w:  jmp pin w               ; it was long enough: wait for the next message
    in osr, 8
.wrap

.program parse              ; machine 1. Autopush after 8 bits.
                            ; Autopull after 5, so an `out` that takes more ends the word
    mov isr, ~y             ; a low, but not of 1 or 2 units. Is it one of 12: 00110?
    set y, 3
    out x, 3
    jmp x!=y flush
    out x, 1
    jmp x-- drain
    push                    ; END: bit 31 is 1. Bits 1 and 0 are 00 if no byte was unfinished
public drain:               ; nothing counts until the word NEW
    out null, 3
flush:                      ; comes here with 3 or 4 bits gone
    out x, 4
test:
    set y, 15
    jmp x!=y drain
    set y, 2                ; low for 8 units: 01010
    out x, 3
    jmp x!=y flush
    out x, 2
    jmp x!=y drain
    out null, 3             ; high for 3: 000111, and then a 0
    out x, 4
    set y, 14
    jmp x!=y test
    mov isr, ~null          ; the word START: all ones
    push
.wrap_target
    set y, 3                ; the groups of a byte
group:
    out x, 1                ; 1000d
    jmp !x 0
    out x, 4
    in x, 1
    out x, 3                ; 00100d
    jmp !x flush
    out x, 3
    in x, 1
    jmp y-- group           ; autopush sends a byte: bit 0 is in bit 7, bit 7 in bit 0, all inverted
.wrap

.program sums               ; machine 2, page 0. Y = two fields of 16 bits: 65535 less a sum of nibbles
again:
    pull
    mov isr, osr
    out x, 1
    jmp !x data
    push                    ; START: tell machine 3 too
    mov y, ~null
    jmp again
data:
    .word 0x80A1            ; pull peek: is this byte the last one? Then it is the check
    out x, 1
    mov osr, isr
    push                    ; the byte, to machine 3
    jmp !x add
    set pins, CLOSE
add:
    mov osr, ~osr
    mov osr, ::osr          ; the byte is on top
nibble:                     ; first the high one, then the low one
    mov isr, y
    in y, 16
    mov y, isr              ; the fields change places
    out x, 4
    jmp s2
s1: jmp y-- s2
s2: jmp x-- s1
    jmp !osre nibble
    jmp again

.program close              ; machine 2, page 1. SL and SH are the sums of the low and the high nibbles
    in osr, 8               ; the check that came
    .word 0x80A1
    out null, 30
    out x, 2
    jmp x-- leave           ; START, or an END in the middle of a byte
    mov osr, ~y             ; SH, SL
    out x, 12               ; SH // 16
    jmp a2
a1: jmp y-- a2
a2: jmp x-- a1
    in y, 4                 ; ~(SL + SH // 16): the high nibble of sum(y)
    out x, 4
    in x, 4                 ; SH % 16: the low one
    mov y, ~x
    out x, 12               ; SL // 16
    jmp b2
b1: jmp y-- b2
b2: jmp x-- b1
    in y, 4                 ; ~(SH + SL // 16): the high nibble of sum(x)
    out x, 4
    in x, 4                 ; SL % 16: the low one
    set x, 2
    in x, 2                 ; 10: not START, not END
    push
    pull                    ; END is done with
leave:
    set pins, SUMS

.program keep               ; machine 3, page 2. Y = 1 less the bytes of this frame
again:
    pull
    mov isr, osr
    out x, 1
    jmp !x data
    out x, 1
    jmp !x sum
    set y, 1                ; START
    jmp again
data:
    mov osr, isr
    jmp y-- d1
d1: set x, 31               ; write, address 960 + Y % 64
    in x, 5
    in y, 6
    in osr, 4               ; bits 4 to 7, then bits 0 to 3: the nibbles have changed places
    in osr, 8
    in null, 4              ; not the last one
    push
    jmp again
sum:
    set pins, CHECK

.program check              ; machine 3, page 3. OSR = sum(x) // 16, sum(x), sum(y) // 16, sum(y), check
    mov x, osr
    out null, 16
    out isr, 8
    push
    pull                    ; the sum that belongs to this check
    mov isr, y
    out y, 8
    mov osr, x
    out x, 8
    jmp x!=y bad
    mov y, isr
    set x, 1
    mov isr, x
    out x, 8
    in x, 8
    push
    pull                    ; the check that belongs to sum(y)
    set x, 31
    in x, 5
    in y, 6
    in osr, 16
    push                    ; it takes the place of the check that came
    mov osr, ~y
    out x, 27               ; 0 for 2 to 33 bytes
    jmp !x good
bad:
    set pins, KEEP
good:
    set x, 15               ; the answer must not start before 576 clocks
r1: jmp x-- r1 [15]
    set pins, SEND

.program send               ; machine 3, page 4
    set y, 0
    mov pindirs, ~null [31] ; low for 481
    set x, 27
a:  jmp x-- a [15]
    mov pindirs, null [31]  ; high for 165
    set x, 5
b:  jmp x-- b [15]
    jmp fetch [13]
fetch:
    set x, 15               ; read address 960 + Y % 64
    mov isr, x
    in y, 6
    push
    pull
    mov isr, ~null          ; the next run is a low
    jmp y-- run [11]
run:
    out x, 1
    mov pindirs, isr [31]   ; one unit is 60 clocks, two are 113
    mov isr, ~isr
    jmp x-- r1
    nop [31]
    nop [20]
r1: jmp !osre more
    out null, 4
    out x, 4
    jmp !x fetch
    nop [21]
    mov pindirs, ~null [31] ; low for 642
    set x, 28
e:  jmp x-- e [20]
    mov pindirs, null
    set pins, KEEP
more:
    jmp run [22]
"""
PAGES = "sums close keep check send".split()


def table():
    """Two tables for machine 3, 256 words each.

    0: by the check as it came (inverted, bit 0 first): the sum(x) it belongs to, on top.
    256: by sum(y): the check of the answer as it goes out, and 15 for "the last byte".
    A sum is its low nibble, then its high nibble inverted.
    """
    def wire(c):
        return int(f"{c ^ 255:08b}"[::-1], 2)

    came, goes = [0] * 256, [0] * 256
    for total in range(256):
        asked = (total % 16) << 4 | (total // 16 ^ 15)
        came[wire(total ^ 167)] = asked << 8
        goes[asked] = wire(total ^ 167) << 8 | 15
    return came + goes


def setup(desk):
    host = desk.host
    p = assemble("".join(f".define {name.upper()} {page}\n" for page, name in enumerate(PAGES)) + SOURCE)
    host.store_write(0, table())
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    for sm, name in enumerate(("wire", "parse", "sums", "keep")):
        host.load_program(p[name], sm)

    wire = SMConfig.for_program(p["wire"]).set_jmp_pin(0).set_in_shift(True, True, 5)
    wire.set_watchdog_ticks(p["wire"].public["late"], 18)
    parse = SMConfig.for_program(p["parse"]).set_in_shift(False, True, 8)
    parse.set_out_shift(False, True, 5).set_tx_link()
    sums = SMConfig().set_set_pins(27, 5).set_in_shift(True, False, 32)
    sums.set_out_shift(False, False, 8).set_tx_link().set_tx_peek()
    answer = SMConfig().set_set_pins(27, 5).set_out_pins(0, 1).set_in_shift(False, False, 32)
    answer.set_out_shift(False, False, 8).set_tx_link()
    for c in (sums, answer):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(0, wire)
    # The machines start 38 clocks before the wires have power. So the first pause gets 41 more.
    host.sm_exec(0, isa.encode_set(isa.SET_X, 31))
    host.sm_exec(0, isa.encode_mov(isa.MOVD_OSR, 0, isa.SRC_X))
    host.sm_exec(0, isa.encode_set(isa.SET_Y, 26))
    host.sm_exec(0, isa.encode_set(isa.SET_X, 15))
    host.sm_exec(0, isa.encode_jmp(isa.JMP_ALWAYS, p["wire"].public["d2"]))
    host.sm_init(1, parse, p["parse"].public["drain"])
    host.sm_init(2, sums)
    host.sm_init(3, answer)
    host.look_up(3, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass
