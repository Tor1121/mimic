"""Bramble Ferry (sheet 46), the device. The chip deals with the wires, the processor with bytes.

    machine 0  edges    finds every change of the four wires at once; sends the answer (pages 0, 1)
    machine 1  widths   measures every run in steps of two clocks and judges the runs of 1 to 6 units
    machine 2  ends     judges the delimiters: 7, 8 or 9 units, or not legal
    machine 3  grammar  judges pause, leader, gap and closing hold, cuts the frame into records
                        and hands them to the processor (pages 2 to 11)

What the processor gets from machine 3, as whole 32-bit words and nothing else:
    16, 17      a request, a receipt has begun (pause, leader and gap were legal)
    a record    six digits of four bits, the sign F and a nibble for the delimiter's kind
                (13 append, 14 replace the last, 15 replace the next-to-last, others: not legal).
                Three digits are the symbols of the record, 1 to 14. Three are its units, which the chip has
                found legal: 5 to 0 for 1 to 6. 6 is a run with an illegal length.
                A record that has not exactly three runs arrives as ones.
and one sign on output pad 12: the message has ended properly (closing hold and release were legal).
What it gives to machine 0: one word for each byte of the answer (six digits, and whether more follow),
or nothing, and then the chip stays silent.

All numbers of clocks are at 48 MHz. A "step" is two clocks, 41.7 ns.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

SOURCE = """
; Flow: edges pushes 0 or 1 and the new mask at each change; widths adds the length of the run that has
; ended; ends does the same for delimiters; machine 3 reads one word for each change. The queues between
; them give it 17 words of time. So it may change its page while a leader is on the wires.
;
; ---------------------------------------------------------------- machine 0
; A wire that is low reads 1, so `mov x, pins` is the mask. Every way through `change` is even and
; the push comes the same number of clocks after the sample: the steps of machine 1 stay in time.
.program edges              ; page 0
closing_hold:               ; the answer ends here. After a silent turn X is 0 and nothing is driven: no change
    mov y, x
    set x, 2 [HOLD_A]
h:  jmp x-- h [31]
    mov pindirs, null
    jmp look
change:
    jmp !x released
    set y, 15
    jmp x!=y other
    in y, 1                 ; a delimiter: 1 above its mask. Y is the mask already
    in x, 4
    jmp look
released:
    set x, 5 [2]
    in null, 5
    jmp x!=y gap
    set y, 3                ; released from the closing mask of a request: soon it is our turn
r:  jmp y-- r [30]
    set pins, P_ANSWER
gap:
    mov y, null
    jmp look
other:
    in null, 1
    in x, 4
    mov y, x
public look:
.wrap_target
    mov x, pins
    jmp x!=y change
.wrap

.program answer             ; page 1. One unit is 15 clocks, the leader 178: U is 309 ns
    set y, WAIT_N
p:  jmp !osre go [7]        ; the processor has given the first byte
    jmp y-- p [6]
    mov x, null             ; it has not: silence
    set pins, P_EDGES
go:
    set x, 2
    mov pindirs, x          ; leader
    set y, 4 [16]
l:  jmp y-- l [31]
    mov pindirs, null [28]  ; gap, 30 clocks
record:
    set y, 2
run:
    out pindirs, 4 [11]     ; a run of x + 1 units
    out x, 4
w:  jmp x-- unit
    jmp y-- run
    mov pindirs, ~null      ; delimiter, 105 clocks
    out x, 8 [31]
    set y, 2
d:  jmp y-- d [22]
    jmp x-- record
    set x, 10
    mov pindirs, x          ; closing hold, 204 clocks: page 0 ends it
    set pins, P_EDGES
unit:
    jmp w [13]

; ---------------------------------------------------------------- machine 1
; OSR is empty until the next change arrives. n is the length of the run in steps.
; Legal: 7-9 14-17 21-24 28-31 36-39 43-46. X is 6 less the units. Longer runs and pauses are counted.
.program widths
.wrap_target
a0: jmp !osre bad1          ; n = 4, 11, 18, 25, 33, 40
    jmp x-- a1
    jmp !osre bad1          ; n = 48: longer than six units
public pause:
    mov x, ~null
count:
    jmp !osre good1         ; first look at n = 49, in a pause at n = 5
    jmp x-- count
good1:
    nop
good:
    jmp tell
raw:
    jmp pause
bad1:
    nop
bad:
    set x, 6
tell:
    in x, 26
    in y, 1                 ; 0 after a pause. Only looked at when X was counted
    in osr, 5
    out y, 32
    jmp !y raw
    set x, 5
    set y, 3
a1: jmp !osre bad [1]       ; n = 5
    jmp !osre bad [1]
    jmp !osre good [1]      ; n = 7
    jmp !osre good [1]
    jmp !osre good [1]
    jmp !osre good1
    jmp y-- a0
    jmp !osre bad1          ; n = 32: five and six units begin one step later
    jmp a0
.wrap
public start:               ; the machines start 58 clocks before the wires have power
    jmp pause [START_B]

; ---------------------------------------------------------------- machine 2
; Words: 26 bits of X, pause, delimiter, new mask. Only a counted run that ends in a new mask
; and is no pause is judged here: 50-54, 57-61, 64-69 steps. ~Y tells: 2 append, 1 last, 0 next-to-last, 3 bad
.program ends
.wrap_target
    pull
    mov isr, osr
    out x, 1
    jmp !x on               ; judged by machine 1
    mov osr, ::isr
    out y, 4
    jmp !y on               ; a release
    out null, 1
    out y, 1
    jmp !y on               ; a pause
    mov osr, ~isr
    out x, 26               ; steps less 49
    jmp x-- c0
    jmp wrong
c0: set y, 2
c:  mov osr, null           ; seven steps: OSR counts them by its bits
i:  jmp x-- j
    jmp here
j:  out null, 5
    jmp !osre i
    jmp y-- c
    jmp wrong
here:
    jmp !y nine
    out null, 5
nine:
    out null, 6
    jmp !osre ok
wrong:
    set y, 3
ok: mov osr, isr
    mov isr, ~y
    in osr, 6
on: push
.wrap

; ---------------------------------------------------------------- machine 3
.program hunt               ; page 2: until a pause ends with the leader of a request or a receipt
again:
    pull
    mov isr, ~osr
    out null, 9
    mov x, osr
    jmp !x again            ; a judged run, not a pause
    mov osr, ~isr
    out x, 4
    set y, 1
    jmp x!=y four
    mov osr, isr
    out null, 6
    out x, 26               ; steps less 5
    set y, 9
s:  jmp x-- s1
    jmp again
s1: jmp y-- s
    mov osr, x
    out null, 9
    mov x, osr
    jmp !x again            ; 527 steps or more: 22000 ns
    set pins, P_LEAD_Q
four:
    set y, 4
    jmp x!=y again
    set pins, P_REPLY

.program reply              ; page 3: 18 to 298 steps, 800 to 12400 ns
    mov osr, isr
    out null, 6
    out x, 26
    set y, 12
s:  jmp x-- s1
    set pins, P_HUNT
s1: jmp y-- s
    set y, 24
t:  jmp x-- t1
    set pins, P_LEAD_R
t1: jmp y-- t
    mov osr, x
    out null, 8
    mov x, osr
    jmp !x yes
    set pins, P_HUNT
yes:
    set pins, P_LEAD_R

.program lead               ; pages 4, 5: 85 to 90 steps, then a release
    pull
    out x, 4
    jmp !x a
    set pins, P_HUNT
a:  mov osr, ~osr
    out null, 2
    out x, 26               ; steps less 49
    set y, 17
s:  jmp x-- s1
    set pins, P_HUNT
s1: jmp x-- s2
    set pins, P_HUNT
s2: jmp y-- s
    set y, 5
w:  jmp !x yes
    jmp x-- w1
w1: jmp y-- w
    set pins, P_HUNT
yes:
    set pins, NEXT_PAGE

.program gap                ; pages 6, 7: 14 to 17 steps, then the first record
    mov pins, null          ; pad 12
    set x, SIGN
    mov isr, x
    push
    pull
    in osr, 4               ; the first mask
    mov osr, ~osr
    out null, 6
    out x, 26               ; steps less 5
    set y, 8
s:  jmp x-- s1
    set pins, P_HUNT
s1: jmp y-- s
    set y, 3
w:  jmp !x yes
    jmp x-- w1
w1: jmp y-- w
    set pins, P_HUNT
yes:
    set pins, NEXT_PAGE

.program records            ; pages 8, 9. ISR holds the first mask of the record
record:
    set y, 2
run:
    pull
    out x, 4
    jmp !x released
    in x, 4
    out x, 1                ; is the next one a delimiter?
    out null, 1
    in osr, 4               ; the units of this run
    jmp !x more
    jmp !y three
    mov isr, ~null          ; not three runs
three:
    pull                    ; the delimiter has ended
    out x, 4
    jmp !x released
    out null, 2
    in osr, 4
    push
    in x, 4
    jmp record
more:
    jmp y-- run
    jmp run
released:
    set pins, NEXT_PAGE

.program closing            ; pages 10, 11: the right mask alone, 100 to 104 steps
    mov x, isr
    set y, MASK
    jmp x!=y no
    mov osr, ~osr
    out null, 2
    out y, 5                ; steps less 49 is 32 and this
    out x, 21
    jmp x-- a
no: set pins, P_HUNT
a:  jmp !x b
    set pins, P_HUNT
b:  mov x, y
    set y, 18
s:  jmp x-- s1
    set pins, P_HUNT
s1: jmp y-- s
    set y, 4
w:  jmp !x yes
    jmp x-- w1
w1: jmp y-- w
    set pins, P_HUNT
yes:
    mov pins, ~null         ; pad 12: the message has ended properly
    set pins, P_HUNT
"""
PAGES = dict(P_EDGES=0, P_ANSWER=1, P_HUNT=2, P_REPLY=3, P_LEAD_Q=4, P_LEAD_R=5)
START_A = 31                # clocks that machine 1 waits before its first instruction
SETTINGS = dict(PAGES, HOLD_A=5, START_B=27, WAIT_N=22, NEXT_PAGE=0, SIGN=0, MASK=0)
STORE = [                   # page: program, what is different in it
    ("edges", {}), ("answer", {}), ("hunt", {}), ("reply", {}),
    ("lead", dict(NEXT_PAGE=6)), ("lead", dict(NEXT_PAGE=7)),
    ("gap", dict(SIGN=16, NEXT_PAGE=8)), ("gap", dict(SIGN=17, NEXT_PAGE=9)),
    ("records", dict(NEXT_PAGE=10)), ("records", dict(NEXT_PAGE=11)),
    ("closing", dict(MASK=5)), ("closing", dict(MASK=9)),
]


def programs(**different):
    defines = dict(SETTINGS, **different)
    return assemble("".join(".define %s %d\n" % d for d in defines.items()) + SOURCE)


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = programs()
    host.pio_compat(outputs=False, pad_inputs=True)     # `mov x, pins` shows the four wires and nothing else
    bus.write(R.PAD_IN_INV, 0xF)                        # 1 is a wire that is low
    for page, (name, different) in enumerate(STORE):
        host.store_page(page, programs(**different)[name])
    for sm, name in enumerate(("edges", "widths", "ends", "hunt")):
        host.load_program(p[name], sm)

    paged = 1 << R.EXTCTRL_PAGES_LSB
    edges = SMConfig.for_program(p["edges"]).set_in_pins(0).set_out_pins(0, 4).set_set_pins(27, 5)
    edges.set_in_shift(False, True, 5).set_out_shift(True, True, 32)
    edges.extctrl |= paged
    widths = SMConfig.for_program(p["widths"]).set_in_shift(False, True, 32).set_out_shift(True, True, 32)
    widths.set_tx_link()
    ends = SMConfig.for_program(p["ends"]).set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    ends.set_tx_link()
    grammar = SMConfig().set_in_shift(False, False, 32).set_out_shift(True, False, 32).set_set_pins(27, 5)
    grammar.set_out_pins(12, 1).set_tx_link()
    grammar.extctrl |= paged
    host.sm_init(0, edges, p["edges"].public["look"])
    host.sm_init(1, widths, p["widths"].public["start"])
    host.sm_init(2, ends)
    host.sm_init(3, grammar)
    for sm in (0, 1):
        host.sm_exec(sm, isa.encode_set(isa.SET_Y, 0))
    host.sm_exec(1, isa.encode_jmp(isa.JMP_ALWAYS, p["widths"].public["start"]) | START_A << 8)
    bus.write(R.INTE, 1 << 3)                           # the interrupt pin: machine 3 has a word
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


# ------------------------------------------------------------------ bytes
REQUEST, RECEIPT = 16, 17


def digits(u):
    """The six digits of a number: its symbols and their units, as the sheet lists them."""
    return 1 + u % 3, 1 + u % 5, 4 + u % 7, 1 + u % 11 // 2, 11 + u % 11 % 2, 1 + u // 33 % 4


def record(u):
    """The same digits in the order in which machine 3 packs them; it counts units down from 6."""
    a, k, b, l, c, m = digits(u)
    return a << 24 | b << 20 | 6 - k << 16 | c << 12 | 6 - l << 8 | 15 << 4 | 6 - m


NUMBER = {record(u): u for u in range(256)}


def check(x, d):
    c = 129 ^ d
    for j, a in enumerate(x):
        c = (c * 37 + (a ^ j) * 19 + c // 16) % 251
    return c


def unpack(numbers, d):
    """The payload, or None."""
    if not 2 <= len(numbers) <= 33 or None in numbers:
        return None
    coded, p = [], 0
    for j, u in enumerate(numbers):
        p = u - 57 * ((p + 3 * j + d) % 4) & 255
        coded.append(p)
    return coded[1:] if check(coded[1:], d) == coded[0] else None


def answer(y, x):
    """One word for each coded byte: symbol and units less one, three times, and 1 if another word follows."""
    words, p, coded = [], 0, [check(y, 1), *y]
    for j, b in enumerate(coded):
        a, k, e, l, c, m = digits(b + 57 * ((p + 3 * j + 1) % 4) & 255)
        h = x[j % len(x)] * (2 * j + 1)
        a, e, c = (1 + (v - 1 + h) % 14 for v in (a, e, c))
        words.append(a | k - 1 << 4 | e << 8 | l - 1 << 12 | c << 16 | m - 1 << 20 | (j + 1 < len(coded)) << 24)
        p = b
    return words


def operate(s, x):
    """The answer to a request, and the state after it."""
    y = []
    for a in x:
        u = a * s[0] + s[1]
        y.append((u ^ s[2]) & 255)
        s = [s[0] + 2 * a & 255, u >> 8, a]
    return y, s


def serve(desk):
    host, bus = desk.host, desk.host.bus
    rxf, txf = R.sm_reg(3, R.SM_RXF), R.sm_reg(0, R.SM_TXF)
    s = [7, 2, 1]
    turn, numbers, want = None, None, None      # numbers is None when the message cannot become valid any more
    several = False
    while True:
        if desk.interrupt():
            for word in bus.read_stream(rxf, 2 if several else 1):     # an empty queue gives 0
                if word in (REQUEST, RECEIPT):
                    turn, numbers = word, []
                    if word == REQUEST:
                        want = None
                elif word and numbers is not None:
                    u, kind = NUMBER.get(word >> 4), word & 15
                    if kind == 13:
                        numbers.append(u)
                    elif turn == REQUEST and kind == 14 and numbers:
                        numbers[-1] = u
                    elif turn == REQUEST and kind == 15 and len(numbers) > 1:
                        numbers[-2] = u
                    else:
                        numbers = None
            several = True
            continue
        several = False
        if numbers is None or not desk.flag(12):
            desk.run(1)
            continue
        if turn == REQUEST:                                 # the message is complete
            x = unpack(numbers, 0)
            if x is not None:
                y, s = operate(s, x)
                want = [(11 * x[-1] + y[0] - y[-1]) % 256]
                send = answer(y, x)
                bus.write_stream(txf, send[:4])
                for word in send[4:]:
                    while not bus.poll() & 1 << 4:          # room in the queue of machine 0?
                        pass
                    bus.write(txf, word)
        else:
            if want is not None and unpack(numbers, 2) == want:
                k = want[0] % len(s)
                s = s[k:] + s[:k]
                s[0] ^= want[0]
            want = None
        numbers = None
