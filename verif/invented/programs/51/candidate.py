"""51 Slate Minnow, the device. The chip deals with the wires, the processor with bytes.

Machine 0  groups   finds every change inside a record, decides which height (1, 2, 3, 4 or 6) a
                    run legally has, or none, and packs one record into one word
Machine 1  marks    measures the delimiters (mask 15): 7 "append", 8 "replace the last", 9 "replace the
                    one before", or none of them. Joins that sign to the record and passes it on
Machine 2  close    page 0: the gap after the leader, idle inside a frame, the closing mask. Reports
                    "the frame ended properly". Page 1: sends the answer, with all its times
Machine 3  front    22000 ns of idle and the leader of a request, or the leader of a receipt

All numbers of clocks are at 48 MHz. The four wires are inverted at the input: a 1 is a wire
pulled low, so the machines see the masks of the sheet. Input pin 26 reads 1 one clock after all
four wires went low. IRQ flags 4, 5 and 6 say "a leader was right, a body begins" to machines
2, 0 and 1. They are only up while nobody compares pins.

What the processor gets, one word per record: up to four symbols (code, mask), the code being the
height the chip has decided on or 0 for a damaged run, and the sign of the delimiter. It never sees
a level, a time or a count. What it gives, one word per record of the answer: the same symbols.
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = False

SOURCE = """
.program groups             ; machine 0. A tick is 1.047 clocks, so 14 ticks are 14.66 clocks, about U
.define ALL_LOW 26
bad:
    mov osr, null           ; code 0: this run is damaged
ok:
    in osr, 3
    in y, 4
run:                        ; 4 ticks after the change was seen
    mov y, pins
    jmp !y public_wait      ; idle: this frame is over
    jmp pin delim
    pull peek               ; the codes of the slots stay at the head of the queue
.wrap_target
slot:                       ; once per U. OSR: three bits per slot, the code of a run that ends in it
    out null, 3 [1]
    mov x, pins             ; 10 ticks after the change was seen: must not have changed yet
    jmp x!=y bad
    mov x, pins             ; now it may change
    jmp x!=y ok
    mov x, pins
    jmp x!=y ok
    mov x, pins
    jmp x!=y ok
    mov x, pins
    jmp x!=y ok
    nop [1]                 ; and from 19 ticks on not any more
.wrap
delim:
    push                    ; one record, or 0 if nothing was between two delimiters
    wait 0 gpio ALL_LOW
begin:
    jmp run [1]
first:                      ; the gap after the leader ends here, or it was too long
    mov x, pins
    jmp x-- begin
    mov x, pins
    jmp x-- begin
    jmp y-- first
public public_wait:
    wait 1 irq 5 [4]
    mov isr, null
    set y, 5
    jmp first

.program marks              ; machine 1
public go:                  ; not a wait: the watchdog would leave from it
    mov x, status           ; IRQ flag 6
    jmp !x go
    irq clear 6
    mov isr, ~null
    push                    ; "a frame begins"
.wrap_target
    wait 1 gpio 26          ; the timeout leaves from here and looks for idle
    set x, 30
early:
    jmp pin e2 [1]
    jmp bad
e2: jmp x-- early
    set y, 3 [1]            ; 3 append, 2 replace the last, 1 replace the one before, 0 damaged
window:
    jmp pin w0              ; low for 97, 112, 127, 142 clocks: must still be low
    jmp bad
w0: set x, 4
w:  jmp pin w2              ; 99 to 107, and so on: may end
    jmp ok
w2: jmp x-- w
    jmp y-- window [2]
bad:
    set y, 0
ok: wait 0 gpio 26
    pull noblock            ; the record, from machine 0
    out x, 4
    jmp x-- many
    jmp n
many:
    set x, 0                ; it had more than four runs
n:  in x, 1
    out x, 28
    in x, 28
    in y, 2
    push
public idle:
    mov x, pins
    jmp !x go
.wrap

.program close              ; machine 2, page 0. Y is the closing mask that is due
public again:
                            ; 16.4 us after an answer only a request can come
    wait 1 irq 4 [20]
begun:
    mov x, pins             ; 24 to 27 clocks of gap
    jmp !x gap
    jmp again               ; too short
gap:
    nop [7]
    mov x, pins             ; 33 to 37
    jmp !x again            ; too long
body:
    jmp pin mark
    mov x, pins
    jmp !x again            ; idle inside the frame
    jmp body
mark:
    wait 0 gpio 26          ; the end of a delimiter: is the next run the close?
    mov osr, null
hold:
    out null, 1 [2]
    mov x, pins
    jmp x!=y body
    jmp !osre hold
    nop [2]
    mov x, pins             ; 199 clocks
    jmp x!=y body
    nop [6]
    mov x, pins             ; 208
    jmp !x end
    jmp body
end:
    mov isr, y              ; "ended properly", with the mask that closed it
    push
    set pins, 1
public request:
    set y, 5
asked:
    mov x, status           ; IRQ flag 4, without the watchdog
    jmp !x asked
    irq clear 4 [16]
    jmp begun

.program send               ; machine 2, page 1. U is 302 ns: the leader is 174 clocks
    pull block
    mov y, osr
    jmp !y quiet            ; the processor says: silence
    set x, 2
    mov pindirs, x          ; leader, 174
    set x, 8 [1]
l1: jmp x-- l1 [18]
    mov pindirs, null [29]  ; gap, 30
run:                        ; 14 k + 3: 17, 31, 45, 59, 87
    out pindirs, 4
    out x, 3                ; k - 1
    out y, 1
h:  jmp !x h1 [12]
    jmp x-- h
h1: jmp y-- run
    mov pindirs, ~null      ; delimiter, 103, or 104 before the close
    set x, 6
l2: jmp x-- l2 [13]
    pull block
    mov y, osr
    jmp y-- run
    set x, 10
    mov pindirs, x          ; close, 203
    set x, 9 [1]
l3: jmp x-- l3 [19]
    mov pindirs, null
    set y, 9                ; now a receipt is due
    set pins, 0
quiet:
    set y, 5
    set pins, 0

.program front              ; machine 3. ISR holds the number of looks in 22000 ns
lost:
    jmp !x since
public again:
    mov x, pins
    jmp !x rest
    jmp again
rest:                       ; seen 0 to 3 clocks late: input 26 falls a clock after the wires rise
    mov y, isr [2]
look:
    mov x, pins
    jmp !x still
    set y, 4                ; early: this can only be the leader of a receipt
    jmp x!=y again
    mov osr, null [6]
    jmp lead
still:
    jmp y-- look
fall:                       ; idle long enough: the leader of a request
    mov x, pins
    jmp !x fall
    set y, 1
    mov osr, null [8]
lead:                       ; 12 clocks after the fall was seen
    out null, 1 [1]
    mov x, pins             ; the last time at 169
    jmp x!=y lost
    jmp !osre lead
    set y, 2
over:
    mov x, pins             ; 173, 176, 179
    jmp !x good
    jmp y-- over
    jmp again
good:
    irq set 4
    irq set 6
    irq set 5
since:                      ; idle, but for some clocks already: fewer looks
    mov y, isr [3]
    jmp y-- fewer
fewer:
    jmp y-- look
"""

CODES = {1: 1, 2: 2, 3: 3, 4: 4, 6: 6}          # height: code. A run with any other length gets 0
START = 0xFFFFFFFF


def runs(t):
    """BYTE TO RUNS: the four heights less one, as a list of (mask, height)."""
    w = []
    for h in sorted(set(t)):
        m = sum(1 << i for i in range(4) if t[i] == h)
        w += [(3, h + 1), (12, 6)] if m == 15 else [(m, h + 1)]
    return w


HEIGHTS = [[b >> 2 * i & 3 for i in range(4)] for b in range(256)]
MATCH = {tuple(runs(t)): t for t in HEIGHTS}


def rank(p, j, d):
    return (p ^ p >> 4 ^ j ^ d) % 4


def check(x, d):
    c = 27 + 17 * d
    for a in x:
        c = (c * 33 ^ a ^ a >> 3 ^ c >> 4) & 255
    return c


def unpack(records, d):
    """The payload of a frame whose edits are done, or None."""
    if not 2 <= len(records) <= 33:
        return None
    data, p = [], 0
    for j, t in enumerate(records):
        if t is None:
            return None
        r = rank(p, j, d)
        p = sum((t[i] - r - i) % 4 << 2 * i for i in range(4))
        data.append(p)
    n = len(data) - 1
    x = data[:n // 2] + data[n // 2 + 1:]
    return x if data[n // 2] == check(x, d) else None


def answer_words(x, y):
    """One word per record: mask, height less one, "more follow"; eight bits each, first at the top."""
    n = len(y)
    coded = y[:n // 2] + [check(y, 1)] + y[n // 2:]
    words, p, low = [], 0, min(x)
    for j, b in enumerate(coded):
        r, h = rank(p, j, 1), x[0] + j * low
        w = runs([((b >> 2 * i) + r + i) % 4 for i in range(4)])
        word = 0
        for i, (m, k) in enumerate(w):
            word |= (1 + (m - 1 + h) % 14 << 4 | k - 1 << 1 | (i + 1 < len(w))) << 24 - 8 * i
        words.append(word)
        p = b
    return words + [0]


class Body:
    """The records of one frame as the signs of the chip come in, edits included."""

    def __init__(self):
        self.records, self.good, self.repaired = [], True, False

    def add(self, word):
        sign, listed, many = word & 3, word >> 2 & 0xFFFFFFF, not word >> 30
        symbols = [listed >> s & 127 for s in (21, 14, 7, 0)]
        w = tuple((s & 15, s >> 4) for s in symbols if s)
        if not w or not sign:                   # nothing between two delimiters, or a bad delimiter
            self.good = False
            return
        t = None if many else MATCH.get(w)      # None: damaged. It may still be replaced
        if sign == 3:
            self.records.append(t)
            return
        self.repaired = True
        back = 1 if sign == 2 else 2
        if len(self.records) < back:
            self.good = False
        else:
            self.records[-back] = t

    def payload(self, d):
        if not self.good or d and self.repaired:
            return None
        return unpack(self.records, d)


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble(SOURCE)
    bus.write(R.PAD_IN_INV, 0xF)
    host.pin_match({0: 1, 1: 1, 2: 1, 3: 1})
    host.store_page(0, p["close"])
    host.store_page(1, p["send"])
    for sm, name in enumerate(("groups", "marks", "close", "front")):
        host.load_program(p[name], sm)

    groups = SMConfig.for_program(p["groups"]).set_in_pins(0).set_jmp_pin(26).set_clkdiv_int_frac(1, 12)
    groups.set_in_shift(False, False, 32).set_out_shift(True, False, 32).set_tx_peek()
    marks = SMConfig.for_program(p["marks"]).set_in_pins(0).set_jmp_pin(26).set_tx_link().set_mov_status(False, 0)
    marks.set_status_irq(6)
    marks.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    marks.set_watchdog_ticks(p["marks"].public["idle"], 216)
    close = SMConfig().set_in_pins(0).set_jmp_pin(26).set_out_pins(0, 4).set_set_pins(27, 5)
    close.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    close.set_mov_status(False, 0).set_status_irq(4)
    close.set_watchdog_ticks(p["close"].public["request"], 684)
    close.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    front = SMConfig.for_program(p["front"]).set_in_pins(0).set_out_shift(True, False, 32)

    host.sm_init(0, groups, p["groups"].public["public_wait"])
    host.put(0, sum(code << 3 * k for k, code in CODES.items()))
    host.sm_init(1, marks, p["marks"].public["go"])
    host.sm_init(2, close, p["close"].public["request"])
    host.sm_init(3, front)
    from mimic import isa
    host.put(3, LOOKS)
    host.sm_exec(3, isa.encode_pull())
    host.sm_exec(3, isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_OSR))
    host.sm_exec(3, isa.encode_jmp(0, p["front"].public["again"]))
    bus.write(R.INTE, RECORD)
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


LOOKS = 349                 # 3 clocks each: the last one 1052 to 1055 clocks after the wires were released
RECORD, ROOM = 1 << 1, 1 << 6      # reasons for the interrupt pin: a word from machine 1, room for one to machine 2


def serve(desk):
    host, bus = desk.host, desk.host.bus
    records, orders = R.sm_reg(1, R.SM_RXF), R.sm_reg(2, R.SM_TXF)
    s, body, due = [32, 8, 4], Body(), None
    while True:
        if desk.interrupt():
            for word in bus.read_stream(records, 2):        # an empty queue gives 0
                if word == START:
                    body = Body()
                elif word:
                    body.add(word)
            continue
        if not bus.poll() & 4:
            continue
        closed = host.get(2)                    # a frame ended properly: with mask 5 or 9
        if closed == 9:
            z = body.payload(2)
            host.put(2, 0)
            if due is not None and z == [due]:
                k = due % 3
                s = s[k:] + s[:k]
                s[0] ^= due
            due = None
            continue
        x, due = body.payload(0), None
        if x is None:
            host.put(2, 0)
            continue
        y = []
        for a in x:
            i = (a ^ s[1]) % 3
            u = a + s[i] & 255
            y.append(u ^ s[i - 1])
            s[i] = u >> 1 | (s[i - 1] & 1) << 7
        due = (5 * x[0] + (y[-1] ^ y[0])) % 256
        words = answer_words(x, y)
        bus.write_stream(orders, words[:2])     # the leader starts
        bus.write_stream(orders, words[2:4])
        if words[4:]:
            bus.write(R.INTE, ROOM)
            for word in words[4:]:
                while not desk.interrupt():
                    desk.run(1)
                host.put(2, word)
            bus.write(R.INTE, RECORD)
