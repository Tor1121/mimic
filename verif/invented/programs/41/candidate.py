"""Willow Fen, the device side.

The chip measures every run, checks every mask, decides which record is whole and which
delimiter it saw, turns five-part groups into bytes, times the turns and sends the answer
from its own tables. The processor gets one word per record (a byte, "whole" or "damaged",
and the kind of delimiter), the signs "the frame ended properly" and "nothing came of it".
It keeps the list of records, calculates, and gives back one number and one hop for each byte
of the answer.

Machine 0  runs     measures the five runs of a record on wire D, which changes at each of them,
                    and refuses a delimiter that is too short
Machine 1  decode   looks the runs up in the store, measures the delimiter; later sends the answer
Machine 2  masks    follows the masks, one after the other, and marks a record that has a wrong one
Machine 3  turns    pauses, leaders, gaps, closing masks, the time of the answer; talks to the processor
Machines 1 and 3 have several pages of program in the store and fetch them by themselves.

Clocks are at 48 MHz. "f" in the comments is the clock at which a change is first seen by WAIT GPIO
or JMP PIN on the wire itself; the pad matches (inputs 26 and 30) show it one clock later.
"""
from itertools import product

from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

# Flags: 0 the first record begins         1 a delimiter has begun, or all wires are released
#        2 the answer may start             3 the answer has ended
#        4 this record is damaged (between frames: an answer will come)
#        5 the leader of the receipt has begun: machine 1 may fetch its page
# Input 26: no wire is low.  Input 30: all four are low.  Input 25: one bit of the CRC unit, which
# machine 1 uses to hand bits to machine 3 (its polynomial makes it a toggle).
SOURCE = """
.program runs               ; machine 0. Y = 42
public fresh:
    wait 1 irq 0            ; the watchdog leads here from the waits below
rec:
    mov isr, null
    mov osr, null           ; counts the runs
    set x, 13               ; the first run is 1 or 2 units, so 13 here stands for 42 later
low:                        ; first look 8 or 9 clocks after the change
    jmp pin edge
    jmp x-- low
lost:                       ; too long
    wait 1 gpio 30
skip:
    wait 0 gpio 30
    jmp rec [2]
hh: nop [1]
high:
    jmp pin h2
    jmp edge
h2: jmp x-- high
    jmp lost
edge:
    in x, 6
    mov x, y
    out null, 6
    jmp !osre more
    wait 1 gpio 30          ; five runs, and now the delimiter
    in null, 2
    push noblock
    set x, 28 [TPAD]
t:  jmp x-- t [2]           ; a delimiter of 7 units lasts at least until now
    in pins, 1
    mov x, isr
    jmp x-- skip
    irq set 4
    jmp skip
more:
    jmp pin hh
    jmp low

.program masks              ; machine 2. The processor's word: closing mask, 3 C 5 A 6 F, 0
c:  out y, 4                ; the next mask of the record
    jmp x!=y odd
    jmp !osre s
    wait 0 gpio 30          ; that was the delimiter, and it ends
.wrap_target
s:  mov isr, null           ; Y is the mask so far
    in pins, 4
    mov x, isr
    jmp x!=y h
.wrap
h:  jmp !x over
    jmp !osre c
    pull peek               ; a new record begins
    out y, 4
    jmp x!=y c
    jmp s                   ; or it is the closing mask
odd:
    irq set 4
    mov osr, ~null          ; what counts now is the next F
    out y, 4
    jmp x!=y wrong
    out null, 8             ; here it is
wrong:
    out null, 20
    mov y, x
    jmp s
over:                       ; all wires released
    irq set 1
    pull
    out x, 4
    jmp x!=y no             ; not from the closing mask
public fresh:
    wait 1 irq 0
    pull peek
    out y, 4                ; so the closing mask cannot be the first of the first record
    jmp s
no: irq set 4
    jmp fresh

.program decode             ; machine 1, page DECODE
public top:                 ; the watchdog leads here in every page of this machine
    wait 1 gpio 30 [8]
    pull noblock            ; five counts of machine 0, or nothing
q:  out x, 6
    in x, 32                ; ask: which length is this?
    jmp !osre q
    set y, 3
a:  pull
    out exec, 16            ; the answer sets X, or flag 4
    in x, 3
    jmp y-- a
    in null, 22 [3]         ; ask: which byte is this?
    pull
    out exec, 16            ; the fifth run
    pull
    irq set 1               ; machine 3 counts from here
    out y, 3                ; what it has to be
    jmp x!=y go
    out null, 1             ; so that the last bit is 0
go: set y, 9 [2]
b:  out x, 1                ; ten bits, 3 clocks each: 1 clock high for a 1
    in x, 1
    jmp y-- b
    set y, 3 [DPAD]
m:  jmp pin m2              ; the delimiter: Y = 2, 1, 0 for 7, 8, 9 units
    jmp en [EPAD]
m2: jmp x-- m
    set x, 5 [1]
    jmp y-- m
    set y, 3 [EPAD]
en: in status, 1           ; Y + 1 pulses
    in status, 1
    jmp y-- en

.program lead               ; machine 1, page LEAD: the leader of the answer, and its first record
    irq clear 2
    irq set 4               ; tells machine 3 that there will be an answer
    wait 1 irq 2
    set x, 2
    mov pindirs, x
    mov osr, ~null
    out y, 7                ; ~Y is the address of the first word
    mov x, ~y
    in x, 32 [9]
    jmp y-- n
n:  pull
    out x, 6                ; the hop
    in x, 32
    out x, 10               ; the byte
    in x, 32 [9]
    out x, 6
    pull
    mov isr, osr            ; four masks
    in x, 4                 ; and the fifth
    in y, 12 [LPAD]
    pull                    ; five lengths less one
    mov isr, isr [LPAD]
    set pins, SEND

.program send               ; machine 1, page SEND. A unit is 15 clocks
    mov pindirs, null [28]
next_one:
    set y, 4
run:
    mov pindirs, isr [10]
    in null, 4
    out x, 3
u:  jmp !x nx
    jmp x-- u [13]
nx: jmp y-- run
    mov pindirs, ~null      ; the delimiter
    mov y, isr
    mov x, ~y
    in x, 32 [15]
    jmp y-- n
n:  pull
    out x, 6
    in x, 32
    out x, 10
    in x, 32 [15]
    out x, 6
    pull
    mov isr, osr
    in x, 4
    in y, 12
    pull
    mov isr, isr [31]
    jmp !x shut [SPAD]
    jmp next_one
shut:
    set x, 10
    mov pindirs, x
    set pins, SHUT

.program shut               ; machine 1, page SHUT
    jmp !x back
    irq clear 5
    set x, 2 [CPAD]
d:  jmp x-- d [30]
    mov pindirs, null
    irq set 3
    set x, 0
    wait 1 irq 5            ; the leader of the receipt, or the watchdog
back:
    set pins, DECODE

.program pause              ; machine 3, page PAUSE. Y rounds are left
    push noblock            ; tells the processor why we are here
    jmp pin entry           ; no wire is low: Y allows for the time since then
again:
    set y, 31
entry:                      ; no WAIT in this page: the watchdog is for the others
    jmp pin e2
    jmp entry
e2: nop [27]
o:  set x, 14
i:  jmp pin i2
    jmp again
i2: jmp x-- i
    jmp y-- o
l:  jmp pin l               ; f + 1
    mov isr, null
    in pins, 11
    mov x, isr
    mov y, osr
    jmp x!=y again          ; only A may be low
    mov isr, null [6]
    set pins, LGAP
public boot:
    jmp entry [BOOT]

.program lgap               ; machine 3, page LGAP: the rest of a leader, and the gap. Y is the leader's mask
    irq set 5               ; machine 1 may fetch its page now
    set x, 6 [G0]
l1: jmp pin early [2]
    jmp x-- l1 [2]
    in pins, 11
    mov x, isr
    jmp x!=y junk
    mov isr, null
    set x, 4
l2: jmp pin gp
    jmp x-- l2
junk:
    set y, 28
    jmp leave
gp: set y, 23               ; for a frame that breaks off while the page changes
    irq clear 1
    irq clear 4
    set x, 10
g1: jmp pin g2
    jmp junk
g2: jmp x-- g1
    set x, 3
g3: jmp pin g4
    jmp ok
g4: jmp x-- g3
    set y, 26 [G2]
    jmp leave
ok: irq set 0
    set pins, FRAME
early:
    set y, 24
leave:
    mov isr, ~null
    in null, 1
    set pins, PAUSE

.program frame              ; machine 3, page FRAME
f0: wait 1 irq 1            ; the watchdog ends this wait when a closing mask is long enough
    jmp pin broke
    set x, 9 [DLY]          ; a delimiter: ten bits from machine 1
b:  in pins, 1
    jmp x-- b [1]
    in status, 1            ; damaged?
    irq clear 4
    set y, 27
    wait 1 gpio 25          ; the delimiter has ended
    jmp pin gone [1]        ; no mask follows it: even the shortest pause is seen here
    in pins, 1 [2]          ; which delimiter it was
    in pins, 1 [2]
    in pins, 1
    push noblock
    jmp f0
c2: jmp pin shut            ; the time in which a closing mask may end
    jmp x-- c2
    jmp f0
shut:
    set x, 0 [SHUT1]        ; machine 2 may want to object
    mov x, status
    jmp !x good
    jmp gone
broke:
    nop [F1]
gone:
    mov isr, null
    set pins, PAUSE
good:
    mov pins, ~null         ; pad 12: the frame ended properly
    set pins, TURN
    nop
    nop                     ; fills the page
public late:                ; word 29, the watchdog: 4.1 us after the last delimiter
    jmp pin broke           ; still too early
    set x, 3 [F0]
    jmp c2

.program turn               ; machine 3, page TURN
    set y, 9
t1: set x, 13 [T0]
t2: jmp x-- t2 [1]
    jmp y-- t1
    mov pins, null
    mov x, status
    jmp !x none
    irq clear 4
    irq set 2
    set x, 31
t3: jmp x-- t3 [6]          ; machine 1 loads a page now
    set pins, RCPT
none:
    mov isr, ~null
    in null, 2
    set y, 10 [T1]
    set pins, PAUSE

.program rcpt               ; machine 3, page RCPT: the pause before the receipt
    wait 1 irq 3
    mov isr, null
    set x, 17
    in x, 5
    set x, 9
    in x, 4
    mov x, isr [R0]
    jmp pin w
    jmp bad
w:  jmp pin w2
    jmp st
w2: jmp x-- w
    set y, 8 [R1]          ; no receipt
    jmp leave
st: in null, 32
    in pins, 11
    mov x, isr
    set y, 4
    mov isr, null
    in y, 3
    in null, 7
    mov y, isr
    jmp x!=y bad            ; only C may be low
    mov isr, null
    set pins, LGAP
bad:
    set y, 31
leave:
    mov isr, ~null
    in null, 1
    set pins, PAUSE
public late:                ; word 29
    jmp 0                   ; an answer may take long
"""
PAGES = "decode lead send shut pause lgap frame turn rcpt".split()
NAMES = {name.upper(): i for i, name in enumerate(PAGES)}
NAMES.update(DPAD=0, TPAD=3, LPAD=20, SPAD=24, CPAD=6, BOOT=9, G0=11, G2=17,
             EPAD=6, DLY=4, F0=1, SHUT1=15, F1=8, T0=13, T1=9, R0=31, R1=29)

ANSWER = 0x380                              # where the words of the answer go
BASE = (3, 12, 5, 10, 6)
SPLIT = [t + (14 - sum(t),) for t in product(range(1, 7), repeat=4) if 8 <= sum(t) <= 13][:256]
CODE = {1: 1, 2: 2, 3: 5, 4: 4, 5: 3, 6: 6}  # a length in the address; 0 and 7 are never asked for
# After (n - 8) / 2 looks machine 0 has counted this far for a run of k units and any legal unit
LOOKS = {1: (3, 5), 2: (10, 13), 3: (17, 20), 4: (24, 27), 5: (32, 35), 6: (39, 42)}


def place(r):
    """The address of the lengths of byte r, in the holes of the other table."""
    if r < 128:
        return (0x40 if r < 64 else 0x380) + r
    part = r >> 4 & 7
    return (1 + part % 4) << 7 | (0x70 if part > 3 else 0) | r & 15


def tables():
    store = [8] * 1024                              # what no legal question asks for
    for c in range(64):
        store[c] = isa.encode_irq(False, False, 4)
    for k, (lo, hi) in LOOKS.items():
        for i in range(lo, hi + 1):
            store[42 - i] = isa.encode_set(isa.SET_X, CODE[k])
    for r, t in enumerate(SPLIT):
        # the first run is counted from 13 instead of 42: it looks 4 units longer
        where = CODE[t[0] + 4] >> 2 | CODE[t[1]] << 1 | CODE[t[2]] << 4 | CODE[t[3]] << 7
        store[where] = CODE[t[4]] << 13 | r << 4 | 8
        store[place(r)] = sum((k - 1) << s for k, s in zip(t, (13, 10, 7, 4, 1)))
    for hop in range(14):
        m = [1 + (b - 1 + hop) % 14 for b in BASE]
        store[48 + m[4]] = m[0] | m[1] << 4 | m[2] << 8 | m[3] << 12
    return store


def word(mask):
    return mask << 28 | 0x3C5A6F0


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    host.store_write(0, tables())
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    host.store_banks(host=0, pages=1)
    for sm, name in enumerate(("runs", "decode", "masks", "pause")):
        host.load_program(p[name], sm)
    bus.write(R.PAD_IN_INV, 0xF)                    # 1 is a wire pulled low
    host.pin_match({0: 0, 1: 0, 2: 0, 3: 0})
    host.pin_match({0: 1, 1: 1, 2: 1, 3: 1}, second=True)
    host.crc_config(0, 1, 1)

    runs = SMConfig.for_program(p["runs"]).set_in_pins(30).set_jmp_pin(3).set_in_shift(False, False, 32)
    runs.set_out_shift(False, False, 30).set_watchdog_ticks(p["runs"].public["fresh"], 500)
    data = SMConfig().set_jmp_pin(30).set_out_pins(0, 4).set_set_pins(24, 3).set_in_shift(True, True, 32)
    data.set_out_shift(False, False, 30).set_mov_status(False, 1).set_tx_link().set_crc()
    data.set_watchdog_ticks(0, 700)
    masks = SMConfig.for_program(p["masks"]).set_in_pins(0).set_in_shift(False, False, 32)
    masks.set_out_shift(False, False, 28).set_tx_peek()
    turns = SMConfig().set_in_pins(25).set_jmp_pin(26).set_out_pins(12, 1).set_set_pins(27, 5)
    turns.set_in_shift(False, False, 32).set_status_irq(4).set_mov_status(False, 0)
    assert p["frame"].public["late"] == p["rcpt"].public["late"]
    turns.set_watchdog_ticks(p["frame"].public["late"], 177)
    for c in (data, turns):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(0, runs)
    host.sm_init(1, data)
    host.sm_init(2, masks)
    host.sm_init(3, turns)
    host.sm_exec(1, isa.encode_set(isa.SET_PINS, 1))            # the CRC unit is on, for good
    bus.write(R.sm_reg(1, R.SM_PINCTRL), data.set_set_pins(27, 5).pinctrl)
    host.put(0, 42)
    host.sm_exec(0, isa.encode_pull())
    host.sm_exec(0, isa.encode_mov(isa.MOVD_Y, 0, isa.SRC_OSR))
    for instr in (isa.encode_set(isa.SET_X, 1), isa.encode_in(isa.SRC_X, 1), isa.encode_in(isa.SRC_NULL, 7),
                  isa.encode_mov(isa.MOVD_OSR, 0, isa.SRC_ISR), isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_NULL),
                  isa.encode_set(isa.SET_Y, 31), isa.encode_jmp(0, p["pause"].public["boot"], 31)):
        host.sm_exec(3, instr)
    host.sm_exec(2, isa.encode_jmp(0, p["masks"].public["fresh"]))
    host.put(2, word(5))
    host.look_up(1)
    bus.write(R.STORE_PTR, ANSWER)
    bus.write(R.INTE, 1 << 3)
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def coded(x, d):
    c = 91 ^ d
    for a in x:
        c = ((c << 3 | c >> 5) ^ a ^ ((c & 7) * 29)) & 255
    return x[::2] + [c] + x[1::2]


def payload(records, d):
    """The bytes of a frame, or None. A record is a number from the chip, or None if it is damaged."""
    if not 2 <= len(records) <= 33 or None in records:
        return None
    p, data = 0, []
    for j, r in enumerate(records):
        p = r ^ (p + j + d) % 4 * 71 & 255
        data.append(p)
    half = len(data) // 2
    x = [0] * (len(data) - 1)
    x[::2], x[1::2] = data[:half], data[half + 1:]
    return x if coded(x, d) == data else None


def words(y, x):
    """For each byte of the answer: which byte (10 bits) and which hop (6 bits)."""
    p, out = 0, []
    for j, b in enumerate(coded(y, 1)):
        r = b ^ (p + j + 1) % 4 * 71 & 255
        hop = (x[j % len(x)] + j) % 14
        out.append((48 + 1 + (5 + hop) % 14) << 10 | place(r))
        p = b
    return out + [0]


def operate(s, x):
    y = []
    for a in x:
        i = (a + s[1]) % 3
        y.append(a ^ s[i])
        s[i] = (s[i] + s[(i + 1) % 3] + a * 3) & 255
    return y


KIND = {6: 7, 4: 8, 0: 9}


def serve(desk):
    host, bus = desk.host, desk.host.bus
    s, z = [6, 17, 89], None                        # z: the receipt we wait for
    records, dead, seen = [], False, False

    def take():
        nonlocal records, dead, z
        w = host.get(3)
        if w == 0xFFFFFFFC:                         # no answer has begun. That is news only if I gave one
            if z is None:
                return
            host.page_load(1, NAMES["DECODE"])
        if w in (0, 0xFFFFFFFE, 0xFFFFFFFC):        # the frame broke off, or never began
            if w and z is not None:
                host.sm_exec(2, isa.encode_pull())  # machine 2 has not used the word for the receipt
            if not w and z is None:
                host.put(2, word(5))
            records, dead, z = [], False, None
            return
        kind = KIND.get(w & 7)
        record = w >> 6 & 255 if w >> 3 & 7 == 4 else None
        if kind == 7:
            records.append(record)
        elif z is None and kind and len(records) >= kind - 7:
            records[7 - kind] = record
        else:
            dead = True

    while True:
        if desk.flag(12) and not seen:
            seen = True
            while desk.interrupt():
                take()
            x = None if dead else payload(records, 0 if z is None else 2)
            if z is not None:
                if x == [z]:
                    k = z % 3
                    s = s[k:] + s[:k]
                    s[0] ^= z
                z = None
            elif x is None:
                host.put(2, word(5))
            else:
                y = operate(s, x)
                z = y[-1] ^ x[0] ^ len(y)
                host.page_load(1, NAMES["LEAD"])
                bus.write_stream(R.STORE_DATA, words(y, x))
                bus.write_stream(R.sm_reg(2, R.SM_TXF), [word(9), word(5)])
                bus.write(R.STORE_PTR, ANSWER)
            records, dead = [], False
        elif desk.interrupt():
            take()
        else:
            seen = seen and bool(desk.flag(12))
            desk.run(1)
