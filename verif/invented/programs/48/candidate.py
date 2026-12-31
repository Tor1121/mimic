"""Hazel Spire (sheet 48), the device.

The chip deals with the wires, the processor with bytes.

Receiving, a chain of queues inside the chip:

  machine 0  sampler   looks at the four wires every second or third clock, measures every run and
                       gives it the sign of its length, measures 22 us of idle
  machine 1  grammar   leader, gap, record body, closing mask, end of the frame (pages of the store)
  machine 2  records   puts the runs of a record in the order of the positions, rejects every width
                       but 1, 2 and 3, carries a record on when a later piece extends it
  machine 3  bytes     turns the positions into a byte, checks that all widths belong to one of the
                       three width patterns (r%3 of the sheet) and says which

Sending: machine 0 changes to a page that turns a byte into masks and unit counts, machine 1 to a
page that times and drives every change.

The processor gets output pad 12, "the frame has ended properly", and one word for each record:

  bits 3..0    width pattern: 3, 1, 2 for r%3 = 0, 1, 2; 0 for a byte without positions. Others: damaged
  bits 11..4   the byte's minority positions, position 0 in bit 4
  bits 18..12  sign of the delimiter: append, replace or extend, or that a frame has begun. Others: damaged
  bits 27..19  sign of the header, if the piece began with one: v and the count. Others: damaged

It does the arithmetic of the sheet, keeps the list of bytes and the state s, and says go.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = False
LISTEN = 1 << 3                 # the interrupt pin: machine 3 has a word
ROOM = 1 << 4                   # or: machine 0 has room for another word
ENDED = 12                      # this output pad: the frame has ended properly

# The sampler watches a run in steps of 14 clocks and shifts this word by one in every step. Its low
# six bits are then different in every step: they are the sign of the run's length. Bit 6 is set when
# the run ends late in its step. With t = clocks - 14 * (n - 1), NAME[n] is t = 12 to 20 and LATE[n]
# t = 21 to 25. Every length that the sheet allows, for every U and however late the wires are seen,
# gets a sign that is asked for below (checked for all of them, see REPORT.md).
CLASSES = 0x114AF50D            # bits 21 and up: how often the idle loop runs until 22 us have passed
NAME = {step: CLASSES >> step - 1 & 63 for step in range(1, 16)}
LATE = {step: 64 | CLASSES >> step & 63 for step in range(1, 16)}
START, START2 = 15, 7           # two names no step has: a request, a receipt has begun
WORDS = dict(
    SAMPLER=0, ENCODER=1, HUNT=2, BODY=3, CLOSE=4, PLAY=5, HUNT2=6, BODY2=7, CLOSE2=8,
    SHUT=NAME[14] & 31, SHUT_=NAME[14] >> 5, SHUT2=LATE[14] & 31, SHUT2_=LATE[14] >> 5,
    GAP=NAME[2], IDLE=(64 | CLASSES >> 21 & 63) >> 1 & 31)

SAMPLER = """
.program sampler                ; Y is the mask of this run. OSR holds CLASSES, shifted once a step
step:
    mov x, pins                 ; 14 clocks after the run began, and every 14 after that
    jmp x!=y ok
    mov x, pins
    jmp x!=y ok
    mov x, pins
    jmp x!=y ok
    mov x, pins
    jmp x!=y ok
    out null, 1
    mov x, pins                 ; 23 and 25: longer than the step's own window
    jmp x!=y other
early:
.wrap_target
    mov x, pins                 ; or 11, too early for anything
    jmp x!=y other
    jmp !osre step
    out null, 6                 ; more than 220 clocks. If it is idle, count on to 22 us
    mov y, osr
    jmp idle
look:                           ; still idle
    jmp !y idle                 ; Y is 0 from 22 us on: only the wires matter
    jmp y-- l1
l1: mov x, status               ; the processor has queued an answer?
    jmp x-- idle
    set pins, ENCODER
ok:
    jmp tell [1]
idle:
    mov x, pins
    jmp !x look
other:
    in status, 1 [1]            ; ends outside the window of its step
tell:
    in osr, 6
    in x, 4                     ; the mask after it
    in y, 8                     ; its own mask, or what was left to count when an idle ended
    push block
    mov y, x
    pull peek [1]               ; CLASSES again: it stays at the head of the queue
.wrap                           ; to `early`
"""

ENCODER = """
.program encoder                ; a byte's minority bits to (mask, units) for machine 1
    pull block                  ; CLASSES
    jmp record
    jmp on                      ; a 0
    in x, 4                     ; a 1: X is 14 minus the mask, Y the units less one
    in y, 3
    push block
on:
    jmp x-- n1                  ; the next position's mask, modulo 14
    set x, 13
n1: jmp y-- n2                  ; and its width, modulo 3: two back is one on
    set y, 2
n2: jmp y-- n3
    set y, 2
n3: jmp !osre bit
    set y, 1
    mov isr, ~y                 ; the delimiter: mask 15, 7 units
    push block
record:
    pull block
    out y, 1
    jmp !y over
    out y, 3                    ; the header: count, mask
    out x, 4
    in x, 4
    in y, 3
    push block
    out x, 4                    ; position 0
    out y, 2
    mov osr, osr
bit:
    out pc, 2
over:
    mov isr, ~null
    push block
    wait 1 irq 0                ; the closing mask is on the wires
    set pins, SAMPLER
"""

HUNT = """
.program hunt                   ; machine 1: wait for 22 us of idle, then leader and gap
.side_set 1 opt                 ; pad 12: the last frame has ended properly
again:
    pull block
    out x, 8                    ; nothing left to count ...
    jmp x-- again
    out null, 5
    out y, 5
    set x, IDLE                 ; ... of a long idle: 22 us are over
    jmp x!=y again
    pull block          side 0
    out y, 12                   ; the leader's mask, then all wires released
    set x, LEADER
    jmp x!=y again
    out null, 1                 ; the two names that a leader can have, NAME[12] and LATE[12]:
    out y, 3                    ; bits 1 to 3 are set
    set x, 7
    jmp x!=y again
    out null, 1
    out x, 1                    ; and bit 5 is bit 6
    out y, 1
    jmp x!=y again
    pull peek                   ; leave it in the queue: it may be 22 us of idle
    out null, 8
    out y, 4                    ; no delimiter straight after the gap
    set x, 15
    jmp x!=y go
    jmp again
go: out y, 7
    set x, GAP
    jmp x!=y again
    pull block
    set pins, BODYPAGE
"""

HUNT2 = """
.program hunt2                  ; the same for a receipt. 22 us of idle end the turn
.side_set 1 opt
again:
    pull peek           side 0
    out x, 8
    jmp x-- look
    out null, 5
    out y, 5
    set x, IDLE
    jmp x!=y look
    set pins, HUNT
look:
    pull block
    out y, 12                   ; the leader's mask, then all wires released
    set x, LEADER
    jmp x!=y again
    out null, 1                 ; the two names that a leader can have, NAME[12] and LATE[12]:
    out y, 3                    ; bits 1 to 3 are set
    set x, 7
    jmp x!=y again
    out null, 1
    out x, 1                    ; and bit 5 is bit 6
    out y, 1
    jmp x!=y again
    pull peek                   ; leave it in the queue: it may be 22 us of idle
    out null, 8
    out y, 4                    ; no delimiter straight after the gap
    set x, 15
    jmp x!=y go
    jmp again
go: out y, 7
    set x, GAP
    jmp x!=y again
    pull block
    set pins, BODYPAGE
"""

BODY = """
.program body                   ; machine 1: the records
.side_set 1 opt
    set x, 15                   ; tell machine 2 and the processor: a frame has begun
    in x, BEGUN
    in x, 9
    push block
first:                          ; the first run of a piece
    pull block                  ; X will be the address of machine 2's routine
    out y, 8
    out x, 4
    jmp !x released
    set x, 9
    jmp x!=y f1
    jmp send
f1: set x, 10
    jmp x!=y run
    jmp send
more:
    pull block
    out y, 8
    out x, 4
    jmp !x dead                 ; idle in the middle of a record
    set x, 15
    jmp x!=y run
    jmp send
run:
    set x, 0
send:
    mov y, ~y
    in osr, 7
    in y, 4
    in x, 5
    push block
    set y, 15
    jmp x!=y more
    jmp first
released:
    set pins, SHUTPAGE
dead:
    set pins, HUNTPAGE
"""

CLOSE = """
.program close                  ; machine 1: was that the closing mask?
.side_set 1 opt
    set x, MASK                 ; Y is still the mask of the run
    jmp x!=y dead
    out y, 5                    ; its name is NAME[14]
    set x, SHUT
    jmp x!=y c2
    out y, 2
    set x, SHUT_
test:
    jmp x!=y dead
    set pins, AFTER     side 1  ; pad 12: the frame has ended properly
c2: set x, SHUT2                ; or LATE[14]
    jmp x!=y dead
    out y, 2
    set x, SHUT2_
    jmp test
dead:
    set pins, HUNTPAGE
"""

PLAY = """
.program play                   ; machine 1: the answer. 15 clocks are a unit, U is 309 ns
.side_set 1 opt
    pull peek                   ; a run of the wires here means that there is no answer
    out null, 8
    mov x, osr
    jmp !x go
    set pins, HUNT
go: set y, 2
    mov pindirs, y              ; leader, 178 clocks
    set x, 21
l1: jmp x-- l1 [7]
    mov pindirs, null [7]       ; gap, 30
    nop [7]
    nop [6]
fetch:
    pull block
    mov x, ~osr
    jmp !x last
    out x, 3
    out y, 4
    mov y, ~y
    jmp y-- show
show:
    mov pindirs, y              ; 14 minus what came
hold:
    jmp !x fetch [6]
    jmp x-- hold [7]
last:
    set y, 10 [3]
    mov pindirs, y              ; closing mask, 203
    irq set 0
    set x, 24
l2: jmp x-- l2 [7]
    mov pindirs, null
    set pins, HUNT2
"""

RECORDS = """
.program records                ; machine 2: X counts the positions down from 14 (mask 1) to 7 (mask 8)
    out y, 4                    ; 15 minus the mask of a run
slot:
    jmp x!=y skip
    in osr, 2                   ; its width: 1, 2 or 3
    out null, 4
    out y, 3                    ; not zero: a length that no position has
    jmp y-- bad
    jmp x-- token
    nop
    nop
    nop                         ; address 9, a header with mask 9
    mov isr, osr                ; address 10, or with mask 10: a new record
    push block
    set x, 14
    jmp token
    nop
delimiter:                      ; address 15
    mov y, isr
    mov isr, osr                ; its class
    push block
    mov osr, x
    mov isr, y
pad:
    in null, 2
    jmp x-- pad
    push block                  ; and the record, position 0 on top
    mov isr, y                  ; the next piece may extend it
    mov x, osr
.wrap
skip:
    in null, 2
    jmp x-- slot
bad:                            ; also when a position does not come after the one before
    set x, 0
    mov isr, ~null
    in null, 12
.wrap_target
token:
    pull block
    out pc, 5
"""

BYTES = """
.program bytes                  ; machine 3
    pull block
    out y, 4
    jmp !y ended
    in y, 2                     ; a header: 1 for mask 10, 2 for mask 9
    in osr, 7
    jmp 0
ended:
    in osr, 7
    pull block
    mov x, null                 ; X is the width that the pattern wants here, 0 when still unknown
    out y, 14                   ; masks above 8
    jmp !y digit
    mov x, ~null
digit:
    out y, 2
    jmp !y none
    jmp !x new
    jmp x!=y wrong
new:
    mov x, y
    in status, 1
    jmp turn
none:
    in null, 1
turn:
    jmp x-- t1
    mov x, null
    jmp loop
t1: jmp !x t2
    jmp loop
t2: set x, 3
loop:
    jmp !osre digit
    in x, 4
    push block
.wrap
wrong:
    mov x, ~null
    in status, 1
    jmp loop
"""


def build(source, **more):
    names = dict(WORDS, **more)
    text = "".join(".define %s %d\n" % (n, v) for n, v in names.items())
    (program,) = assemble(text + source).values()
    return program


def setup(desk):
    host, bus = desk.host, desk.host.bus
    request = dict(LEADER=1, BEGUN=7, BODYPAGE=WORDS["BODY"], HUNTPAGE=WORDS["HUNT"], SHUTPAGE=WORDS["CLOSE"], MASK=5, AFTER=WORDS["PLAY"])
    receipt = dict(LEADER=4, BEGUN=3, BODYPAGE=WORDS["BODY2"], HUNTPAGE=WORDS["HUNT2"], SHUTPAGE=WORDS["CLOSE2"], MASK=9, AFTER=WORDS["HUNT"])
    pages = dict(SAMPLER=build(SAMPLER), ENCODER=build(ENCODER), HUNT=build(HUNT, **request), HUNT2=build(HUNT2, **receipt),
                 BODY=build(BODY, **request), BODY2=build(BODY, **receipt), PLAY=build(PLAY),
                 CLOSE=build(CLOSE, **request), CLOSE2=build(CLOSE, **receipt))
    for name, program in pages.items():
        host.store_page(WORDS[name], program)
    records, last = build(RECORDS), build(BYTES)
    host.load_program(pages["SAMPLER"], 0)
    host.load_program(pages["HUNT"], 1)
    host.load_program(records, 2)
    host.load_program(last, 3)
    host.pio_compat(outputs=False, pad_inputs=True)     # inputs: the pads alone
    bus.write(R.PAD_IN_INV, 0xF)                        # 1 is a wire pulled low

    sampler = SMConfig.for_program(pages["SAMPLER"]).set_in_pins(0).set_set_pins(27, 5).set_in_shift(False, False, 32)
    sampler.set_out_shift(True, False, 15).set_mov_status(False, 2).set_tx_peek()
    sampler.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    grammar = SMConfig().set_out_pins(0, 4).set_set_pins(27, 5).set_in_shift(False, False, 32)
    grammar.set_out_shift(True, False, 32).set_tx_link().set_tx_peek()
    grammar.set_sideset(2, optional=True).set_sideset_pins(12)
    grammar.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    middle = SMConfig.for_program(records).set_in_shift(False, False, 32)
    middle.set_out_shift(True, False, 32).set_tx_link()
    end = SMConfig.for_program(last).set_in_shift(False, False, 32).set_out_shift(True, False, 30)
    end.set_tx_link().set_mov_status(False, 15)
    host.sm_init(0, sampler)
    host.put(0, CLASSES)
    host.sm_exec(0, isa.encode_set(isa.SET_Y, 0))
    host.sm_exec(0, 0x80A1)                             # pull peek
    host.sm_exec(0, isa.encode_jmp(0, 0) | 31 << 8)     # setup ends 38 clocks before the wires have power
    host.sm_init(1, grammar)
    host.sm_init(2, middle, records.symbols["token"])
    host.sm_init(3, end)
    bus.write(R.INTE, LISTEN)                           # what raises the interrupt pin
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


REVERSED = [int(format(i, "08b")[::-1], 2) for i in range(256)]
APPEND, REPLACE, EXTEND = ((NAME[k], LATE[k]) for k in (7, 8, 9))
# A header's sign: the class of its count, and 1 (mask 10, v = 1) or 2 (mask 9, v = 0) above it.
HEADER = {mask << 7 | NAME[count + 1]: (v, count)
          for mask, v, most in ((1, 1, 3), (2, 0, 4)) for count in range(most + 1)}
HEADER[2 << 7 | LATE[5]] = (0, 4)     # five units can last that long


def width_pattern(r):
    """What machine 3 has in X after eight positions whose widths follow r%3."""
    return (r - 1) % 3 + 1


class Record:
    """One record as the chip names it. `dead`: no later piece can make it whole."""

    def __init__(self, word, before):
        self.pattern, self.places, header = word & 15, word >> 4 & 255, word >> 19
        if header:
            self.header, self.dead = HEADER.get(header), before is not None
        else:                               # it did not begin with a header: only an extension may do that
            self.header, self.dead = (before.header, before.dead) if before else (None, True)

    def byte(self, p, d, j):
        """The coded byte, or None if the record is damaged or not the one due here."""
        if self.dead or not self.header:
            return None
        v, count = self.header
        r = (p + d + 2 * j) % 4
        if self.places.bit_count() != count:
            return None
        if self.pattern != (width_pattern(r) if count else 0):
            return None
        return REVERSED[self.places if v else self.places ^ 255] - 13 * r & 255


def check_byte(x, d):
    c = 53 + d
    for j, a in enumerate(x):
        c = ((c ^ a) * 17 + (j + 1) * (a >> 3) + c // 4) & 255
    return c


def payload(records, d):
    if not 2 <= len(records) <= 33:
        return None
    coded, p = [], 0
    for j, record in enumerate(records):
        p = record.byte(p, d, j)
        if p is None:
            return None
        coded.append(p)
    x = coded[:1] + coded[2:]
    return x if check_byte(x, d) == coded[1] else None


def words(y, x):
    """The answer for machine 0: for each coded byte the header's count, the minority positions
    and where the two rotations (masks modulo 14, widths modulo 3) begin."""
    n, p, out = len(x), 0, []
    for j, b in enumerate(y[:1] + [check_byte(y, 1)] + y[1:]):
        r = (p + 1 + 2 * j) % 4
        t = REVERSED[b + 13 * r & 255]                  # position 0 is the top bit of the sheet's t
        v = 1 if t.bit_count() < 4 else 0
        places = t if v else t ^ 255
        h = x[(3 * j + 1) % n] + n
        word = 1 | places.bit_count() << 1 | 13 - (8 + v + h) % 14 << 4 | 13 - h % 14 << 8 | r % 3 << 12
        for i in range(8):
            word |= (2 | places >> i & 1) << 14 + 2 * i
        out.append(word)
        p = b
    return out + [0, CLASSES]                           # the end, and the sampler's word again


def serve(desk):
    host, bus = desk.host, desk.host.bus
    s = [3, 7, 13]
    direction, want = 0, None                           # want: the receipt that would be right
    records, dead = [], True
    busy, over = 0, False                               # over: this end has been dealt with
    while True:
        if not desk.interrupt():
            if desk.flag(ENDED) and not over:
                over, busy = True, 0
                s, direction, want = end(desk, records, dead, s, direction, want)
                dead = True
            else:
                over = over and desk.flag(ENDED)
                busy = 0
                desk.run(1)
            continue
        busy += 1
        if busy < 3:                                    # one word at a time, as a rule
            got = [host.get(3)]
        else:                                           # it comes faster: three. Zero: the queue was empty
            got = bus.read_stream(R.sm_reg(3, R.SM_RXF), 3)
        for word in filter(None, got):
            kind = word >> 12 & 127
            if kind in (START, START2):
                records, dead = [], False
                if kind == START:
                    direction = 0                       # no receipt came
            elif not dead:
                if kind in APPEND:
                    records.append(Record(word, None))
                elif kind in REPLACE + EXTEND and records and not direction:
                    records[-1] = Record(word, records[-1] if kind in EXTEND else None)
                else:
                    dead = True                         # a wrong delimiter, or nothing to edit


def end(desk, records, dead, s, direction, want):
    """A frame has ended properly: if its bytes are right too, do what the sheet says."""
    x = None if dead else payload(records, direction)
    if direction:                                       # a receipt
        if x is not None and x == want:
            k = x[0] % 3
            s = s[k:] + s[:k]
            s[0] ^= x[0]
        return s, 0, None
    if x is None:
        return s, 0, None
    s, y = s[:], []
    for a in x:
        i = s.index(max(s))
        u = s[i]
        y.append(a + u + 17 * i & 255)
        s[i] = u // 2 + a & 255
    answer(desk, words(y, x))
    return s, 2, [x[-1] ^ y[-1] ^ 3 * len(x) & 255]


def answer(desk, send):
    """Keep the queue of machine 0 filled. While it does so the interrupt pin means: there is room."""
    bus, txf = desk.host.bus, R.sm_reg(0, R.SM_TXF)
    bus.write_stream(txf, send[:3])                     # CLASSES is still in it, so there is room for three
    # The first of these words starts the encoder: some 115 clocks later it has taken CLASSES and
    # that word, 120 later the next one. The words of a second burst arrive 225, 270 and 320 clocks
    # after the first word, or later, so there is room for three again.
    bus.write_stream(txf, send[3:6])
    bus.write(R.INTE, ROOM)
    for word in send[6:]:
        while not desk.interrupt():
            desk.run(1)
        bus.write(txf, word)
    bus.write(R.INTE, LISTEN)
