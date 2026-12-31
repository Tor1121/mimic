"""The device of sheet 42, SAFFRON GULL, on a Mimic chip.

    setup(desk)   loads the chip, before the wires have power
    serve(desk)   what the processor does from power-up on; it never ends

What the chip does, without the processor

  Machine 0 looks at the four wires. It measures every run, writes one slot of
    five bits for it (one or two units, and the levels) and finds the end of a
    frame. Between frames it waits for the right leader. During an answer it
    hands the words of the processor to machine 1, one for each byte, and it
    holds the closing mask and lets it go. Pages MAIN, GATE, FEED.
  Machine 1 turns three slots into a number from 1 to 120, with two look-ups in
    the store and a compare of all the bits, and sends the number to machine 3
    over a line of its own (the check unit, one bit wide). 0 stands for three
    runs that no byte has. In an answer it goes the other way: two places in
    the store and a row give twelve runs, already shifted. Pages READ, SEND.
  Machine 2 measures the delimiters (mask 15) and the closing mask, and says 7,
    8, 9 or bad, and for the end: right or not.
  Machine 3 checks the leader and the gap, measures the pause before a request
    and the time that a receipt may take, puts the two numbers of a record and
    the sign of machine 2 into one word for the processor, and beats the time
    of an answer. Pages FRAME, RECEIPT, AFTER, PAUSE0 to PAUSE3.

What the processor gets: 0 (leader and gap were right), and one word for each
record: its two numbers and the sign that the chip has decided on. It never
sees a level, a time or a count. It puts the two numbers together to a byte,
carries out the repairs, keeps the state and checks the check byte. For an
answer it gives the chip one word for each byte, all in one go. The chip
decides when each of them is due.

The flags between the machines: OPEN (machine 1 may send the number of a second
half), READY (a frame may begin; from page RECEIPT: too late), OVER (the frame
is over), BEAT (the next number, or the next unit of an answer), ANSWER (words
have come, or the last one has), MARK (machine 1 has taken a word).
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

PAGES = {name: i for i, name in enumerate(
    "MAIN GATE FEED READ SEND FRAME RECEIPT AFTER PAUSE1 PAUSE2 PAUSE3".split())}
FLAGS = dict(OPEN=2, READY=3, OVER=4, BEAT=5, ANSWER=6, MARK=7)

SOURCE = """
.program main
rec:
    in null, 10             ; writes what is left of the record
    mov isr, status         ; ones: the mark of a first word
    wait 0 gpio 26          ; at the start of page MAIN: the gap
e:  mov osr, pins           ; only the four wires: the flags may change here
    out y, 4
    jmp !y e                ; mask 15 lasts
    jmp test [MAIN_D]
long:
    in status, 5            ; two slots, so that a closing mask can be read
    jmp hit
brief:
    set y, 15               ; levels that no run has
hit:
    in y, 4
    in osr, 1
    mov osr, pins
    out y, 4
    jmp !y delim
test:                       ; y: the levels of the run that has just begun
    jmp pin end
    .word 0x80a1            ; pull peek: bit 15 is 1, the constant STEP
again:
    out null, 15            ; now the lowest bit says: one unit. The second time it is 0
    mov x, pins
    jmp x!=y brief          ; 11 clocks or less, or 20 to 25
    mov x, pins
    jmp x!=y hit [1]
    mov x, pins
    jmp x!=y hit [1]
    mov x, pins
    jmp x!=y hit [1]
    jmp !osre again [1]
.wrap_target                ; longer than two units
    mov x, pins
    jmp x!=y long
.wrap
delim:                      ; machine 1 may still be busy with the word before
    jmp rec [20]
    nop
end:
    set pins, GATE          ; 31: the watchdog comes here as well

.program gate
    mov x, ~isr
    jmp !x o                ; not one run since the pause: less to wait for
    irq set OPEN [15]
    push [OVER_D]
o:  jmp pin o1 [31]
    jmp o                   ; the page came too early: first let the wires rest
o1: irq set OVER [6]
    irq clear OVER
    irq clear OPEN
a:  irq clear BEAT          ; machine 1 may talk to nobody
    mov x, status
    jmp !x feed             ; the processor has written an answer
    mov osr, pins           ; bit 19: READY
    out null, 19
    out x, 1
    jmp !x a
b:  jmp pin b               ; 22,000 ns of rest are over
    irq clear READY
    set y, 14               ; mask 1
c:  mov x, pins
    jmp x!=y wrong
    out null, 1 [4]         ; ten rounds: twenty bits are gone already
    jmp !osre c
    set pins, MAIN
feed:
    pull
    pull
    in osr, 32              ; as good as a push
    irq set ANSWER
    set pins, FEED          ; 28: here page MAIN wraps
wrong:
    set pins, GATE

.program feed
g:  wait 1 gpio 23
    pull
    in osr, 32
    out null, 31
    out x, 1
    jmp x-- last            ; bit 31 marks the last word, it holds the closing mask
    set x, 11               ; MARK is gone long before this ends, the next comes long after
g0: jmp x-- g0 [7]
    jmp g
last:
    irq set ANSWER
    set x, CLOSE_X [CLOSE_D]
l:  jmp x-- l [9]
    mov pindirs, null
    irq clear ANSWER
    irq clear BEAT [6]      ; raised by the start of page READ
    jmp b
late:                       ; another mask, or no receipt in time (READY is set)
    irq clear READY
    set pins, GATE
b:  mov osr, pins
    out null, 19
    out x, 1
    jmp x-- late
    jmp pin b
    set y, 11 [11]          ; mask 4
c:  mov x, pins
    jmp x!=y late
    out null, 1 [3]
    jmp !osre c
    set pins, MAIN          ; 28: here page MAIN wraps
    nop
    nop
    jmp g                   ; 31: the watchdog

.program read
    jmp pin c               ; 0: a word that is not the first of its record
start:
    pull
    mov x, osr
    out pc, 5               ; the lowest bits say what it is
c:  mov y, status
    jmp !y start            ; more words behind it: too many runs
a:  out null, 12            ; three slots of five bits: three levels of each name a place
    mov y, osr
    in osr, 3
    out null, 5
    in osr, 3
    out null, 5
    in osr, 3
    push
    pull
    out isr, 8              ; there: where the 15 bits stand in full, and the answer
    in x, 2
    mov x, osr
    push
    mov isr, x
    pull
    out x, 16
    mov osr, null           ; not the same: number 0
    jmp x!=y s
    mov osr, isr
s:  wait 1 gpio 18          ; OPEN: mask 15 has begun, or the frame is over
    irq wait BEAT
o:  out null, 1             ; every 1 turns the line to machine 3 round
    jmp !osre o
    jmp start
    set pins, SEND          ; 30: the processor has an answer
    jmp a                   ; 31: the first word of a record

.program send
    irq set MARK
    pull
    out isr, 10
    push
    mov y, osr
    pull
    mov x, osr
    mov osr, y
    out isr, 10
    push
    mov y, osr
    pull
    in osr, 15
    in x, 15
    mov x, y
    mov y, isr
A:  mov osr, y              ; the row and the next slot of five bits name a place
    in x, 5
    in osr, 5
    push
    out null, 5
    mov y, osr
    pull
    wait 1 irq BEAT
    out pindirs, 4          ; there: the mask, and one unit or two
    out pc, 5
double:
    wait 1 irq BEAT
single:
    jmp !y e
    jmp A
over:
    set pins, READ
e:  wait 1 irq BEAT
    mov pindirs, ~null

.program times
over:                       ; y counts from the last delimiter: 0 at the right end
    jmp y-- wrong
    set y, 5
    jmp t
wrong:
    set y, 4
    jmp t
st: set y, 2 [6]            ; mask 15 has begun, one or two clocks ago
    irq set OPEN [30]
    irq clear OPEN [22]
    irq set OPEN [6]
    irq clear OPEN [K_FIRST]
k:  jmp pin k1              ; still low: long enough for 7, 8, 9 (y = 2, 1, 0)
    jmp bad
k1: set x, 4                ; the end may come now
l:  jmp pin m
    jmp t
m:  jmp x-- l
    jmp y-- k [2]
b:  jmp pin b               ; longer than 9
bad:
    set y, 3
t:  mov isr, y              ; the sign for machine 3
    push
    mov y, osr [ACTIVE_D]
.wrap_target
p:  jmp pin st              ; looks at mask 15 every second clock, at OVER in between
    mov x, status
    jmp pin st
    jmp x-- over
    jmp pin st
    mov x, status
    jmp pin st
    jmp x-- over
    jmp pin st
    jmp y-- p
.wrap

.program frame
    jmp early
arm:
    pull noblock            ; the sign for an end that nobody has waited for
    irq set READY
s:  jmp pin s
    set x, LEAD_X
l1: jmp x-- l1 [LEAD_D]
    wait 0 gpio 26
    wait 1 gpio 26
    nop [GAP_D]
    wait 1 gpio 26
    wait 0 gpio 26
    push                    ; 0: leader and gap were right
c:  mov isr, ~null          ; a new record
.wrap_target
l:  wait 1 irq BEAT         ; eight bits of machine 1
    set y, 7 [1]
i:  in pins, 1
    jmp y-- i
.wrap
early:                      ; the last part of the pause
    set x, FRAME_X
e:  jmp pin e1
    set pins, PAUSE2
e1: jmp x-- e
    jmp arm
public poll:
    mov x, status           ; 22: the watchdog. No number is coming: is there a sign?
    jmp x-- l
    out null, 32 [1]        ; throws the old sign away, autopull gets the new one
    in osr, 3
    push
    out null, 2
    out x, 1                ; bit 2: the frame is over
    jmp !x c
    set pins, AFTER

.program receipt
    wait 1 gpio 26
    set y, 8 [7]            ; 12,400 ns
o:  set x, 31
s:  jmp pin s1
    set x, 19 [4]           ; the start was seen up to five clocks late
l1: jmp x-- l1 [LEAD_D]
    wait 0 gpio 26 [3]
    wait 1 gpio 26
    nop [GAP_D]
    wait 1 gpio 26
    wait 0 gpio 26
    push
c:  mov isr, ~null
l:  wait 1 irq BEAT
    set y, 7 [1]
i:  in pins, 1
    jmp y-- i               ; the wrap leads to l
s1: jmp x-- s
    jmp y-- o
    irq set READY           ; too late: machine 0 leaves page FEED
    nop
    set pins, PAUSE3
    mov x, status           ; 22: the watchdog
    jmp x-- l
    out null, 32 [1]        ; throws the old sign away, autopull gets the new one
    in osr, 3
    push
    out null, 2
    out x, 1
    jmp !x c
    set pins, AFTER

.program after
    jmp st                  ; 0. During an answer ANSWER and MARK choose one of 0 to 3
    jmp long                ; 1: a new word, so a delimiter first
    set pins, RECEIPT       ; 2: that was the last one
    jmp t1 [TICK_D]
st: set y, 1                ; time for the processor. y: were the wires quiet?
    set x, AFTER_X
a1: jmp pin a2
    set y, 0
a2: jmp x-- a1 [AFTER_D]
    mov osr, pins
    out null, 29
    out x, 1
    jmp x-- go
    jmp !y p2
    set pins, PAUSE1
    nop
p2: set pins, PAUSE2
go: irq clear ANSWER        ; the leader of the answer
    set y, 2
    mov pindirs, y
    set x, 24
lp: jmp x-- lp [6]
    mov pindirs, null [GAP_T]
    set x, 1
    jmp lg
long:
    set x, LONG_X
lg: irq clear MARK
lq: jmp x-- lq [LONG_D]
t1: irq set BEAT [3]        ; one unit, 15 clocks
    mov osr, ~pins
    out null, 29
    out pc, 2
"""
PAUSE = """
.program pause
    set y, %d
    set x, %d [%d]
    jmp q
f:  jmp pin g
    pull noblock            ; signs of machine 2 that nobody waits for
    jmp pin g
    out null, 1
    jmp pin g
    jmp f
g:  set y, 12
    set x, %d
    jmp q
o:  set x, 31
    pull noblock
    out null, 1
q:  jmp pin q1
    jmp f
q1: jmp x-- q
    jmp y-- o
    set pins, FRAME
"""
# Delays in clocks or rounds, found by measuring on the wires.
TUNE = dict(MAIN_D=4, CLOSE_X=26, CLOSE_D=27, K_FIRST=27, OVER_D=21, ACTIVE_D=0,
            LEAD_X=20, LEAD_D=7, GAP_D=22, FRAME_X=30,
            AFTER_X=26, AFTER_D=7, TICK_D=7, GAP_T=14, LONG_X=18, LONG_D=4)
ACTIVE = 38                     # machine 2: rounds from the last delimiter to the right end
# (y, x, delay) from the start of a page to the next request, and x for a pause seen from its first edge on.
PAUSES = dict(PAUSE0=(13, 16, 1, 30), PAUSE1=(3, 5, 1, 30), PAUSE2=(7, 25, 0, 24), PAUSE3=(2, 16, 0, 24))
STEP = 1 << 15                  # machine 0: stays in its queue, every answer ends with a new one

MASKS = [3, 5, 6, 9, 10, 12]


def halves():
    """The 120 ways to take three masks from the list, in the order of the sheet: number -> masks."""
    table = []
    for n in range(120):
        left, masks = MASKS[:], []
        for k in (6, 5, 4):
            masks.append(left.pop(n % k))
            n //= k
        table.append(tuple(masks))
    return table


HALVES = halves()
NUMBER = {masks: n for n, masks in enumerate(HALVES)}
CLOSING = {5: 125, 9: 126}      # the numbers that stand for a closing mask


def run_word(masks, units):
    """Three runs as machine 0 writes them: 1 for one unit, then the levels of D, C, B, A."""
    return sum(((2 - k) << 4 | m ^ 15) << 5 * i for i, (m, k) in enumerate(zip(masks, units)))


def units(first, second):
    """How long each run of a record lasts, 1 or 2 units, for its two halves."""
    left = sorted(second)
    a = left.index(second[0])
    left.remove(second[0])
    high = a + 3 * left.index(second[1])        # the record is number first + 120 * high
    u, result = NUMBER[first] + 120 * high, []
    for k in range(6, 0, -1):
        result.append(1 + u % 2)
        u //= k
    return result


def differences(value):
    """Machine 1 sends by turning a level round. The turns for a low, seven bits and a last low."""
    levels = [0] + [value >> 6 - i & 1 for i in range(7)] + [0]
    return sum((a ^ b) << i for i, (a, b) in enumerate(zip(levels, [0] + levels)))


def tables(p):
    """The store of 1,024 words, where the 120 halves are, and the row for each shift."""
    store = [None] * 1024
    send = p["send"].symbols
    row = [16 + h for h in range(15)]                   # the last one: closing mask
    for h in range(14):                                 # mask and length of a run -> pins, and where to go on
        for m in MASKS:
            for k in (1, 2):
                pins = 1 + (m - 1 + h) % 14
                store[row[h] << 5 | (2 - k) << 4 | m ^ 15] = pins | send["single" if k == 1 else "double"] << 4
    last = row[14]
    for m in MASKS:
        for k in (1, 2):
            store[last << 5 | (2 - k) << 4 | m ^ 15] = 10 | send["over"] << 4
    keys = {}
    for masks, n in NUMBER.items():
        keys[masks] = [(1, run_word(masks, units(masks, tuple(m for m in MASKS if m not in masks)))),
                       (0, run_word(masks, units(tuple(m for m in MASKS if m not in masks), masks)[3:]))]
    for m in CLOSING:
        keys[m] = [(1, (m ^ 15) << 10 | 0x3FF)]
    index = {}
    for key, words in keys.items():
        w = words[0][1]
        cell = (w & 7) << 6 | (w >> 5 & 7) << 3 | w >> 10 & 7
        assert store[cell] is None
        store[cell], index[key] = 0, cell
    place = {}
    free = [a for a in range(256) if store[4 * a] is None and store[4 * a + 3] is None]
    for key, words in keys.items():
        turns = differences(NUMBER[key] + 1 if key in NUMBER else CLOSING[key])
        # The lowest bit of the place is the ninth turn. The lower half may only hold words with bit 8 clear.
        a = next(a for a in free if a & 1 == turns >> 8 and (a > 127 or not words[0][1] >> 8 & 1))
        free.remove(a)
        for first, w in words:
            store[4 * a + 3 * first] = w
        store[index[key]] = (turns & 255) << 8 | a
        place[key] = a
    return [0 if w is None else w for w in store], place, row


def check(x, d):
    c = 17 + d
    for a in x:
        c = (c * 39 + (a ^ c) * 7 + a) & 255
    return c


def whole(records, d):
    """The payload of a frame, from its list of pairs of numbers, or None."""
    if not 2 <= len(records) <= 33:
        return None
    coded, p = [], 0
    for j, (a, b) in enumerate(records):
        if not (1 <= a <= 120 and 1 <= b <= 120):
            return None
        first, second = HALVES[a - 1], HALVES[b - 1]
        if set(first) & set(second):
            return None
        left = [m for m in MASKS if m not in first]
        i = left.index(second[0])
        left.remove(second[0])
        value = a - 1 + 120 * (i + 3 * left.index(second[1])) - 97 * ((p ^ j ^ d) & 3)
        if not 0 <= value <= 255:
            return None
        coded.append(value)
        p = value
    x = coded[:0:-1]
    return x if check(x, d) == coded[0] else None


def reply(y, x, place, row):
    """One word for each coded byte of the answer: the places of its two halves and the row of its shift."""
    words, p = [], 0
    for j, b in enumerate([check(y, 1)] + y[::-1]):
        u = b + 97 * ((p ^ j ^ 1) & 3)
        p = b
        first, left = HALVES[u % 120], [m for m in MASKS if m not in HALVES[u % 120]]
        i, k = u // 120 % 3, u // 360
        second = [left.pop(i), left.pop(k), left[0]]
        shift = (x[-1 - j % len(x)] ^ j) % 14
        words.append(4 * place[first] + 3 | 4 * place[tuple(second)] << 10 | row[shift] << 20)
    words.append(4 * place[HALVES[0]] + 3 | 4 * place[HALVES[0]] << 10 | row[14] << 20 | 1 << 31)
    return words


def programs():
    names = {**PAGES, **FLAGS, **TUNE}
    text = SOURCE
    for name, first in PAUSES.items():
        text += (PAUSE % first).replace("program pause", "program " + name.lower())
    text = text.replace(".program pause3\n", ".program pause3\n    mov isr, ~null\n    push\n")
    text = text.replace(".program pause2\n", ".program pause2\n    jmp pin e\n    jmp f\ne:\n")
    return assemble("".join(".define %s %d\n" % item for item in names.items()) + text)


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = programs()
    desk.store, desk.place, desk.row = tables(p)
    host.store_write(0, desk.store)
    host.store_banks(host=1, pages=1)
    for name, page in PAGES.items():
        words = list(p[name.lower()].instructions)
        assert len(words) <= 32, (name, len(words))
        assert name not in ("GATE", "FEED") or words[p["main"].wrap] >> 5 in (0, 0x700), name
        host.store_write(32 * page, words + [0] * (32 - len(words)))
    first = dict(enumerate(("GATE", "READ", "times", "PAUSE0")))
    for sm, name in first.items():
        host.load_program(p[name.lower()], sm)
    bus.write(R.PAD_OE_INV, 0)
    host.pin_match({0: 1, 1: 1, 2: 1, 3: 1})
    host.pin_match({0: 0, 1: 0, 2: 0, 3: 0}, second=True)
    pages = 1 << R.EXTCTRL_PAGES_LSB

    runs = SMConfig().set_in_pins(0).set_jmp_pin(26).set_set_pins(27, 5).set_out_pins(0, 4)
    runs.set_wrap(p["main"].wrap_target, p["main"].wrap)
    runs.set_in_shift(True, True, 15).set_out_shift(True, False, 30).set_mov_status(False, 2)
    runs.set_tx_peek().set_watchdog_ticks(31, 35)
    runs.extctrl |= pages
    codes = SMConfig().set_jmp_pin(18).set_set_pins(27, 5).set_out_pins(0, 4)
    codes.set_in_shift(False, False, 32).set_out_shift(True, False, 9).set_tx_link().set_crc()
    codes.set_watchdog_ticks(p["read"].symbols["start"], 1500).set_mov_status(False, 1)
    codes.extctrl |= pages
    times = SMConfig().set_jmp_pin(30).set_mov_status(False, 0).set_status_irq(FLAGS["OVER"])
    times.set_wrap(p["times"].wrap_target, p["times"].wrap)
    times.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    frame = SMConfig().set_in_pins(25).set_jmp_pin(26).set_set_pins(27, 5).set_out_pins(0, 4)
    frame.set_wrap(p["frame"].wrap_target, p["frame"].wrap).set_mov_status(False, 1)
    frame.set_in_shift(False, False, 32).set_out_shift(True, True, 31)
    frame.set_tx_link().set_watchdog_ticks(p["frame"].symbols["poll"], 11)
    frame.extctrl |= pages

    # The line from machine 1 to machine 3 is a check unit one bit wide: a 1 turns it round.
    host.crc_config(0, 1, 1, residue=1)
    on = SMConfig().set_set_pins(R.VPIN_CRC_LSB, 3).set_crc()
    host.sm_init(1, on)
    host.sm_exec(1, isa.encode_set(isa.SET_PINS, 1))
    host.sm_init(1, codes, p["read"].symbols["start"])
    host.sm_init(2, times)
    host.put(2, ACTIVE)
    host.sm_exec(2, isa.encode_pull())
    host.sm_exec(2, isa.encode_jmp(0, p["times"].symbols["p"]))
    host.sm_init(3, frame)
    host.sm_init(0, runs, p["gate"].symbols["a"])
    host.put(0, STEP)
    host.look_up(1)
    bus.write(R.INTE, 1 << 3)
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def serve(desk):
    host, bus = desk.host, desk.host.bus
    txf = R.sm_reg(0, R.SM_TXF)
    state, sound, records, wanted = [23, 41, 62, 90], False, [], None
    while True:
        desk.run(1)
        if not desk.interrupt():
            continue
        word = host.get(3)
        if word == 0:                               # the leader and the gap were right
            sound, records = True, []
            continue
        if word == 0xFFFFFFFF:                      # no receipt came
            wanted = None
            continue
        a, b, sign = word >> 11 & 127, word >> 3 & 127, word & 7
        whole_word = word >> 19 == 0x1FFF
        if not sign & 4:                            # a delimiter: 2, 1, 0 for 7, 8, 9 units
            drop = 2 - sign
            if sign == 3 or drop > len(records) or drop and wanted:
                sound = False
            if sound:
                del records[len(records) - drop:]
                records.append((a, b) if whole_word else (0, 0))
            continue
        d = 2 if wanted else 0
        x = None
        if sound and sign == 5 and word >> 11 == 0x1FFFFF and b == CLOSING[(5, 9, 9)[d]]:
            x = whole(records, d)
        sound = False
        if wanted:
            if x == wanted:
                k = x[0] % 4
                state = state[k:] + state[:k]
                state[0] ^= x[0]
            wanted = None
        elif x is not None:
            y = []
            for v in x:
                u = state.pop((v ^ state[0]) & 3)
                y.append(v - u & 255)
                state.append(u + 5 * v + 1 & 255)
            wanted = [(3 * x[0] + y[0] + y[-1]) % 256]
            words = [30] + reply(y, x, desk.place, desk.row) + [STEP]
            bus.write_stream(txf, words[:4])
            words = words[4:]
            if words:
                bus.write(R.INTE, 1 << 4)           # now it says: room in the queue
                while words:
                    if desk.interrupt():
                        host.put(0, words.pop(0))
                    else:
                        desk.run(1)
                bus.write(R.INTE, 1 << 3)
