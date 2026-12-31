"""Orchid Sound. Four wires, runs of 1 to 4 units, records with repairs, an answer and a receipt.

The chip finds every edge, measures and judges every run, packs four runs into one word, says how
each record and the message ended, and makes every wire change of the answer. The processor gets
symbols (number of the mask, number of the width) and signs, keeps the list of records, decodes,
checks, calculates the answer and keeps the state.

Machine 0  edges    22 us of idle, the leader, then a mark (flag 0) for every change of the wires
Machine 1  runs     names the width of a run, 1 to 4 units, or says that it has none of them
Machine 2  longs    names a long run: the delimiters 7, 8, 9 and the closing mask
Machine 3  frame / pack / send, three pages of the store: words for the processor, then the answer

Runs end up in machine 3 through the queues 1 -> 2 -> 3. All times are in clocks of 48 MHz.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

# Flags seen as pins: 16 = flag 0 "the wires changed", 17 = flag 1 "the leader was good",
# 21 = flag 5 "a message may start now". Pin 26: exactly the expected leader is on the wires.
# Pin 30: all wires are released. 1 is a wire that is pulled low (PAD_IN_INV).
SOURCE = """
.program edges              ; machine 0. ISR: the pins of an idle line. OSR: LEAD. JMP PIN: 26
public rearm:               ; the timeout of both waits for a fall: 22 us of idle
    irq set 5
quiet:
    wait 0 gpio 30
    mov x, status
    jmp !x hunt             ; no message may start now
    irq clear 5
    mov x, osr
l1: jmp pin l2
    jmp hunt                ; another mask, or too short
l2: jmp x-- l1
    set x, 5
w1: jmp pin w2
    jmp good
w2: jmp x-- w1              ; and then it is too long
public hunt:
    mov y, pins             ; a line that is stuck low stays here
    mov x, isr
    jmp x!=y hunt
    nop [10]                ; every way to a wait for the next fall takes 18 to 20 clocks
    jmp quiet
good:
    mov x, isr
    push                    ; starts machine 1
    mov isr, x
    irq set 1 [1]
    irq clear 1 [8]
    wait 0 gpio 30
change:
    mov y, pins
    irq set 0 [3]
    mov x, isr
    irq clear 0
    jmp x!=y watch [2]      ; the next look comes 12 clocks after the one that saw the change
    jmp quiet [4]           ; idle: the message is over
.wrap_target
watch:                      ; every second clock
    mov x, pins
    jmp x!=y change
.wrap

.program runs               ; machine 1. JMP PIN: 16. To machine 2: 1 no width, 2 width, 4 mask
public start:
    pull
    push                    ; starts machine 2
    mov x, null
    set y, 8
g1: jmp pin bad             ; the pause after the leader is too short
    jmp y-- g1
    set y, 1
    jmp last
public bad:                 ; also the timeout of a run without end
    mov y, ~null
width:                      ; 2 clocks after the poll that saw the change
    in y, 3
    in x, 4
    push
    mov osr, pins
    out x, 4
    set y, 15
    jmp !x start            ; released: over
    jmp x!=y run
    set y, 28               ; all four wires: a delimiter is longer than this
d1: jmp pin bad
    jmp y-- d1
.wrap_target
long:                       ; 70 clocks after the mark: machine 2 measures the rest
    wait 1 gpio 16
    jmp width
run:
    set y, 4
    jmp last
unit:                       ; 14 clocks for each unit: 8 are right, 6 are not
    jmp pin width [1]
    jmp pin width [1]
    jmp pin width [1]
    jmp pin width [1]
    jmp pin bad [1]
    jmp pin bad [1]
last:
    jmp pin bad
    jmp y-- unit
.wrap

.program longs              ; machine 2. JMP PIN: 16. To machine 3: 1 idle now, 3 name, 7 from machine 1
close:
    set y, 4
    jmp end
.wrap_target
public bad:                 ; also the timeout of a run without end
    mov y, null
end:
    wait 0 gpio 16          ; 5 clocks after the mark: from here on in step with the wires
    in pins, 1
    mov x, isr
    in y, 3
    pull
    in osr, 7
    push
    jmp !x begin
public start:
    pull
begin:
    set x, WAIT7
    set y, 3
a1: jmp pin bad
    jmp x-- a1 [2]
    jmp pin bad             ; 99 clocks after the mark
v1: jmp pin end [1]         ; 100. 3, 2, 1: a delimiter of 7, 8, 9 units
    jmp pin end [1]
    jmp pin end [1]
    jmp pin end [1]
    jmp pin end [1]
    jmp pin bad [1]
    jmp pin bad [1]
    jmp y-- v1
    set x, WAITC
c1: jmp pin bad
    jmp x-- c1
    set x, 3
u1: jmp pin close           ; 202 to 208
    jmp x-- u1
    wait 1 gpio 16
.wrap

.program frame              ; machine 3, page 0: the pause after the leader
    pull
    out x, 7
    jmp !x good
    out null, 3
    out x, 1
    jmp x-- over
    in x, 8                 ; an empty record: this message is wrong for good
    push
    jmp fine
good:
    out x, 4
    jmp x-- over            ; released again at once
fine:
    set pins, PACK
over:                       ; the message broke off: the word 7
    set x, 7
    mov isr, x
    push

.program pack               ; machine 3, page 1: four runs and a delimiter make a word
rec:
    set y, 4
sym:
    pull
    in osr, 6
    out null, 6
    out x, 1
    jmp x-- special
    out x, 4
    jmp x-- over            ; released after a run
    jmp y-- sym
bad:                        ; a wrong run, or a fifth one: this record has no value
    mov isr, ~null
    set y, 0
    jmp sym
special:
    out y, 3
    out x, 1
    jmp x-- last
    mov osr, ~isr
    out x, 4
    jmp x-- bad             ; not all four wires
    in y, 2
    push
    jmp rec
last:                       ; a long run, then released: the end if it was the closing mask
    in y, 3
    in null, 3
    push
    set pins, SEND
over:                       ; the message broke off: X is 7
    mov isr, x
    push
    set pins, FRAME

.program send               ; machine 3, page 2. OSR counts as empty after 24 bits
    pull                    ; records less one, 0 for silence
    out y, 6
    jmp !y done
    set x, 2
    mov pindirs, x [31]     ; the leader: 176
    set x, 3 [15]
a:  jmp x-- a [31]
    mov pindirs, null [28]  ; 31
more:
    pull
run:
    out pindirs, 4          ; 14 for each unit and 3
    out x, 2
b:  jmp x-- b [13]
    jmp !osre run
    mov pindirs, ~null [31] ; 104
    set x, 1 [4]
c:  jmp x-- c [31]
    jmp y-- more
    set x, 10
    mov pindirs, x [31]     ; the end: 204
    set x, 4 [10]
d:  jmp x-- d [31]
    mov pindirs, null [31]
    nop [8]
    irq set 5               ; the receipt may start
    wait 0 gpio 30          ; the timeout of all three leads to late
    wait 1 gpio 17
    wait 0 gpio 30
done:
    set pins, FRAME
public late:
    irq clear 5
    in x, 3                 ; the word 7: no receipt
    push
    jmp done
"""
FRAME, PACK, SEND = 0, 1, 2
NAMES = dict(FRAME=FRAME, PACK=PACK, SEND=SEND, WAIT7=20, WAITC=19)
LEAD = 82                               # turns of two clocks that the leader lasts at least
QUIET, LATE, ENDLESS, POWER = 1038, 561, 397, 17

# The words of machine 3. Bits 2 to 7 of a record are ones. An empty queue reads as 0.
NOTHING = 7                             # the message broke off, or no receipt came
ENDS = 0xD60, 0xE60                     # the closing mask, held rightly, of a request and of a receipt


# ---------------------------------------------------------------- bytes and symbols
def parity(v):
    return -1 if bin(v).count("1") & 1 else 1


def transform(b):
    t = [b >> 2 * i & 3 for i in range(4)]
    return [sum(v * parity(i & j) for j, v in enumerate(t)) + 6 * (i != 0) for i in range(4)]


CODE = [[tuple((1 + 4 * (i % 2) + u % 4, 1 + (u // 4 + r) % 4) for i, u in enumerate(transform(b)))
         for b in range(256)] for r in range(4)]
BYTE = [{w: b for b, w in enumerate(words)} for words in CODE]


def check(x, d):
    c = 155 + 7 * d
    for a in x:
        c = ((c << 1 | c >> 7) + (a ^ c) + 3 * a) & 255
    return c


def encode(x, d):
    p, out = 0, []
    for j, b in enumerate(x[::-1] + [check(x, d)]):
        out.append(CODE[(j + d + p // 8) & 3][b])
        p = b
    return out


def decode(records, d):
    """The payload of the records that are left, or None."""
    if not 2 <= len(records) <= 33:
        return None
    p, coded = 0, []
    for j, w in enumerate(records):
        p = BYTE[(j + d + p // 8) & 3].get(w)
        if p is None:
            return None
        coded.append(p)
    x = coded[-2::-1]
    return x if check(x, d) == coded[-1] else None


def answer(x, s):
    y, s = [], list(s)
    for a in x:
        i = a % 3
        y.append(a ^ s[i])
        v = (s[i] + a + 1) & 255
        s = [(b + v) & 255 if j != i else v for j, b in enumerate(s)]
    return y, s


def answer_words(x, y):
    n, words = len(x), []
    for j, w in enumerate(encode(y, 1)):
        h = x[j % n] ^ x[-1 - j % n] ^ n
        words.append(sum((1 + (m - 1 + h) % 14 | k - 1 << 4) << 6 * i for i, (m, k) in enumerate(w)))
    return [len(words) - 1] + words


# ---------------------------------------------------------------- the chip
def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    for page, name in ((FRAME, "frame"), (PACK, "pack"), (SEND, "send")):
        host.store_page(page, p[name])
    for sm, name in enumerate(("edges", "runs", "longs", "frame")):
        host.load_program(p[name], sm)
    bus.write(R.PAD_IN_INV, 0xF)
    expect(host, 0)
    host.pin_match({0: 0, 1: 0, 2: 0, 3: 0}, second=True)

    edges = SMConfig.for_program(p["edges"]).set_jmp_pin(26).set_in_pins(0)
    edges.set_mov_status(False, 0).set_status_irq(5).set_watchdog_ticks(p["edges"].public["rearm"], QUIET)
    runs = SMConfig.for_program(p["runs"]).set_jmp_pin(16).set_in_pins(0).set_tx_link()
    runs.set_watchdog_ticks(p["runs"].public["bad"], ENDLESS - 70)
    runs.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    longs = SMConfig.for_program(p["longs"]).set_jmp_pin(16).set_in_pins(30).set_tx_link()
    longs.set_watchdog_ticks(p["longs"].public["bad"], ENDLESS - 211)
    longs.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    frame = SMConfig().set_out_pins(0, 4).set_set_pins(27, 5).set_tx_link()
    frame.set_in_shift(False, False, 32).set_out_shift(True, False, 24)
    frame.set_watchdog_ticks(p["send"].public["late"], LATE)
    frame.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(0, edges, p["edges"].public["hunt"])
    host.put(0, LEAD)
    host.sm_exec(0, isa.encode_pull())
    host.sm_exec(0, isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_PINS))
    host.sm_init(1, runs, p["runs"].public["start"])
    host.sm_init(2, longs, p["longs"].public["start"])
    host.sm_init(3, frame)
    bus.write(R.INTE, 1 << 3)                       # the interrupt pin: a word from machine 3
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    # The machines start about 40 clocks before the wires have power: so the first idle time begins later.
    host.sm_exec(0, isa.encode_jmp(isa.JMP_ALWAYS, p["edges"].public["hunt"], POWER))
    host.enable_in_sync(15)


def expect(host, receipt):
    """Which leader may start the next message: A for a request, C for a receipt."""
    leader = 4 if receipt else 1
    host.pin_match({wire: leader >> wire & 1 for wire in range(4)})


# ---------------------------------------------------------------- the processor
class Records:
    """The list W of the sheet, as the delimiters edit it."""

    def __init__(self):
        self.list, self.wrong = [], False

    def take(self, word):
        kind, runs = word & 3, word >> 8            # 3 append, 2 insert, 1 replace, 0 a wrong delimiter
        w = tuple((run & 15, 4 - (run >> 4)) for run in (runs >> 18, runs >> 12 & 63, runs >> 6 & 63, runs & 63))
        if self.wrong or not runs or not kind or (kind < 3 and not self.list):
            self.wrong = True
        elif kind == 3:
            self.list.append(w)
        elif kind == 2:
            self.list.insert(-1, w)
        else:
            self.list[-1] = w


def serve(desk):
    host, bus = desk.host, desk.host.bus
    to_wires = R.sm_reg(3, R.SM_TXF)
    state, z, records = [1, 0, 2], None, Records()  # z: the receipt to come, or None for a request
    from_wires, words = R.sm_reg(3, R.SM_RXF), []
    while True:
        while not words:
            count = 2 if desk.interrupt() else 1    # two at once when they have piled up
            while not desk.interrupt():
                desk.run(1)
            words = [w for w in bus.read_stream(from_wires, count) if w]
        word = words.pop(0)
        if word >> 2 & 63 == 63:                    # a record
            records.take(word)
            continue
        got, records = records, Records()
        receipt = z is not None
        if word == NOTHING:
            if receipt:
                z = None
                expect(host, 0)
            continue
        x = decode(got.list, 2 * receipt) if word == ENDS[receipt] and not got.wrong else None
        if receipt:
            host.put(3, 0)
            if x == z:
                k = z[0] % 3
                state = state[k:] + state[:k]
                state[0] ^= z[0]
            z = None
            expect(host, 0)
        elif x is None:
            host.put(3, 0)
        else:
            y, state = answer(x, state)
            send = answer_words(x, y)
            bus.write_stream(to_wires, send[:4])   # the queue holds four
            for w in send[4:]:
                while not bus.poll() & 0x80:
                    pass
                bus.write(to_wires, w)
            expect(host, 1)                         # at least 204 clocks and 800 ns before the receipt
            z = [(x[0] + 5 * y[0] + y[-1]) % 256]
