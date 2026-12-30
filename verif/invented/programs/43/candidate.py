"""Marble Estuary (sheet 43): the chip is the device, the processor calculates.

The path of a message through the chip, each arrow a FIFO link:

    wires -> machine 0 -> machine 1 -> machine 2 -> machine 3 -> processor
             samples      measures     recognises   counts the
             the wires    every run    leader, gap, delimiters and
                                       W and end    the closing mask

Machine 3 also sends the answer, bit for bit and mask for mask. So all decisions
about time are taken in the chip. The processor receives, for each record, its data
bits (a pair for each: 01 is "0", 10 is "1", 11 is "the long-run mask, same value as before")
with one of the signs append, replace or extend, and the signs "a request
begins", "a receipt begins", "the frame was closed" and "the frame is dead". It
returns one verdict to each closed frame: silence, or the bytes of an answer.

All numbers of clocks are at 48 MHz.
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

# Pages of the store. Machines 2 and 3 have more program than 32 words.
PAGES = "idle lead body start rec dead refuse send tail".split()
NAMES = {name.upper(): page for page, name in enumerate(PAGES)}

SOURCE = """
; ---------------------------------------------------------------- machine 0
; One sample of the four wires every 2 + 106/256 clocks (50.3 ns): six to a unit U.
.program sample
    nop [17]                ; the machines start before the wires have power
.wrap_target
    in pins, 4
.wrap

; ---------------------------------------------------------------- machine 1
; Six samples are a unit. A run of k units (k*U to k*U+55 ns) has 6k-1 to 6k+2 samples, and from
; k = 6 on also 6k+3. What comes out, one word for each unit:
;   0 to 15    a new run begins, with this mask        (NEW)
;   all ones   the run goes on for another unit        (SAME)
;   31         the run that just ended had a wrong length (BAD), then the NEW of the next one
; The CRC unit counts units here. Its polynomial is 0, so it only shifts a 1 out to the left, one
; place for each unit, and input 24 ("the CRC is right", it is 0) says: the sixth unit or later.
.program units
.side_set 1 opt
late:
    jmp pin good
bad:
    in status, 5
public good:
    mov y, x
    out x, 4
    jmp x!=y bad                    ; 1 sample
    out x, 4
    jmp x!=y bad                    ; 2
    in y, 4             side 0
    out x, 4
    jmp x!=y bad                    ; 3
.wrap_target
    out x, 4
    jmp x!=y bad                    ; 4, 10, 16 ...
    out x, 4
    jmp x!=y good                   ; 5
    out x, 4
    jmp x!=y good                   ; 6
    out x, 4
    jmp x!=y good                   ; 7
    out x, 4
    jmp x!=y good                   ; 8
    out x, 4
    jmp x!=y late                   ; 9, 15 ...
    in null, 1          side 1
    in status, 32
.wrap

; ---------------------------------------------------------------- machine 2
; Its wrap is 31 to 24 in all three pages.
.program idle               ; page IDLE: 22 us of idle, or the start of a receipt
    jmp x-- i1              ; from LEAD, in the middle of an idle time: Y is set
look:
    mov x, osr
    jmp !x first
lost:
    pull
    jmp look
first:                      ; the first unit of an idle time
    set y, 17
    mov isr, y
    in status, 2
    mov y, isr              ; 71: 72 more units must follow
i1: pull
    mov x, ~osr
    jmp !x s [4]
    jmp pin reply           ; machine 3 saw this fall at the right time for a receipt
    jmp look
s:  jmp y-- i1
    pull
    mov x, osr
    set y, 31
    jmp x!=y sure
    jmp lost                ; BAD: the 73rd unit was not complete
reply:
    irq clear 4
    set y, 4
    jmp chk
sure:
    set y, 1
chk:                        ; address 24. Y is the mask of the leader
    mov x, osr
    jmp x!=y other
    set pins, LEAD
other:                      ; SAME and BAD may come before the leader, another mask not
    out null, 4
    mov x, osr
    jmp !x lost
    pull
    nop

.program lead               ; page LEAD: 12 units of leader, 2 of idle. Y is the leader's mask
    mov isr, y
    set y, 10
l1: pull
    mov x, ~osr
    jmp !x l2
fail:
    set x, 0
    set pins, IDLE
l2: jmp y-- l1
    pull
    mov x, osr
    jmp !x gap
    jmp fail
gap:
    pull
    mov x, ~osr
    jmp !x g2
    jmp fail
g2: pull
    mov x, ~osr
    jmp !x long
    mov x, osr
    set y, 31
    jmp x!=y begin
    jmp fail
begin:
    push                    ; "a frame begins": 1 a request, 4 a receipt
    set pins, BODY          ; the first NEW of the first record stays in OSR
long:                       ; three units of idle: the frame has broken off here
    set y, 17
    mov isr, y
    set x, 1
    in x, 2
    mov y, isr              ; 69
    set pins, IDLE

.program body               ; page BODY: the pieces between the delimiters, two bits a unit
new:
    out x, 2                ; the wires B and A
    out y, 3                ; D and C, and 1 above them for BAD
    jmp x!=y odd
    jmp !x freed            ; 0: all released
    set y, 3
    jmp x!=y data           ; mask 5 is 01, mask 10 is 10
tick:                       ; mask 15: the piece is complete,
    push                    ; and 0 follows for every further unit of the delimiter
    pull
    mov x, ~osr
    jmp !x tick
    in x, 6                 ; 48 to 63 at its end, or 32 if it ended between two units
    push
    jmp new
freed:
    push                    ; the last piece, and all ones: released
    mov isr, ~null
    push
    set pins, IDLE
odd:                        ; mask 9 is 11, everything else is damage
    jmp y-- o1
o1: jmp x!=y damage
    set y, 1
    jmp x!=y damage
    set x, 3
    nop
data:
    in x, 2
w:  pull                    ; address 24
    mov x, ~osr
    jmp !x same
    jmp new
damage:
    set y, 1
    mov isr, ~y             ; fifteen pairs 11 and one 10: this piece cannot become good or all ones
    jmp w
same:
    in isr, 2

; ---------------------------------------------------------------- machine 3
.program start              ; page START
    pull
    mov isr, osr
    in status, 2
    push                    ; to the processor: 7 "a request begins", 19 "a receipt begins"
    set pins, REC

.program rec                ; page REC: pieces and delimiters. The wrap is 31 to 0
    pull
    mov isr, osr            ; a piece
    set y, 5
p:  pull
    mov x, osr
    jmp !x q
    mov x, ~osr
    jmp !x ended            ; released, and no delimiter came: was it the closing mask?
    jmp dead                ; a delimiter of less than 7 units
ended:                      ; the closing mask is 14 equal units with nothing before them
    mov osr, isr
    out y, 4
e:  out x, 4
    jmp x!=y no
    jmp !osre e             ; 24 bits
    mov x, osr
    jmp x!=y no             ; the last 4 of 28
    in status, 2
    push                    ; to the processor: "closed" by mask 5 or by mask 9
    set pins, SEND
no: set pins, REFUSE
s:  jmp y-- r
dead:                       ; more than 9 units
    set pins, DEAD
q:  jmp y-- p
    set y, 2
r:  pull
    mov x, osr
    jmp !x s
    out null, 4
    out x, 1
    jmp !x dead             ; the delimiter ended between two units
    in y, 2
    push                    ; to the processor: a piece and 2 append, 1 replace, 0 extend

.program dead               ; page DEAD: nothing counts until the wires are released
again:
    pull
    mov x, ~osr
    jmp !x free
    jmp again
free:
    set pins, REFUSE

.program refuse             ; page REFUSE
    mov isr, ~null
    push                    ; to the processor: all ones, "the frame is dead"
    set pins, START

.program send               ; page SEND: the verdict, leader and records. A unit is 15 clocks
    pull                    ; 0 is silence, 2 (the mask of the leader) an answer
    mov x, osr              ; it comes at least 100 clocks after the frame: the change of the page
    jmp !x quiet
    mov pindirs, x          ; the leader: 177 clocks, so U is 307
    set x, 28 [1]
a:  jmp x-- a [5]
    mov pindirs, null [20]  ; 30 clocks to the first unit
fetch:                      ; a record: 4 bits mask of "1", 4 mask of "0", 16 data (two for each unit),
    pull                    ; 4 closing mask after the last record, else 0, 4 long-run mask (reversed)
    mov isr, osr
    out null, 4
    out y, 4
u:  out x, 2                ; every way through takes 15 clocks and drives the wires in the sixth
    jmp x-- u1
u1: jmp !x is0
    jmp x-- u2
u2: jmp !x is1
    mov pindirs, ::isr
    jmp cont
is1:
    mov pindirs, isr
    jmp cont
is0:
    nop [1]
    mov pindirs, y [1]
cont:
    jmp !osre u [7]
    out y, 4 [4]
    mov pindirs, ~null      ; the delimiter: 105 clocks
    set x, 14 [3]
dl: jmp x-- dl [5]
    jmp !y fetch
    nop [8]
    mov pindirs, y          ; the closing mask, 204 clocks. The processor is silent now, so the
quiet:                      ; change of the page takes always the same time
    set pins, TAIL

.program tail               ; page TAIL: the end of the closing mask, then the time for the receipt
    set x, 12 [11]
b:  jmp x-- b [6]
    mov pindirs, null [31]
    nop [5]
    set y, 7
    jmp pin o [10]          ; still quiet 750 ns after the end
    jmp over
o:  set x, 31
v:  jmp pin v1
    irq set 4               ; a fall in time
    jmp over
v1: jmp x-- v
    jmp y-- o [4]
over:
    set pins, START
"""


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    host.load_program(p["sample"], 0)
    host.load_program(p["units"], 1)
    host.load_program(p["idle"], 2)
    host.load_program(p["start"], 3)
    bus.write(R.PAD_IN_INV, 0xF)                                # 1 is a wire that is pulled low
    host.pin_match({0: 0, 1: 0, 2: 0, 3: 0}, second=True)       # input 30: all released
    bus.write(R.CRC_POLY_A, 0)
    bus.write(R.CRC_RES_A, 0)
    bus.write(R.CRC_INIT_A, 1 << 28)                            # 0 after four shifts
    bus.write(R.CRC_CTRL, 1 << 2)                               # USE_INIT_A

    sample = SMConfig.for_program(p["sample"]).set_in_pins(0).set_in_shift(True, True, 32)
    sample.set_fifo_join("rx").set_clkdiv_int_frac(2, 106)
    units = SMConfig.for_program(p["units"]).set_out_shift(True, True, 32).set_in_shift(False, True, 4)
    units.set_mov_status(False, 15).set_tx_link().set_sideset_pins(24).set_crc().set_jmp_pin(24)
    parse = SMConfig().set_wrap(24, 31).set_set_pins(27, 5).set_jmp_pin(20)
    parse.set_out_shift(True, False, 32).set_in_shift(False, False, 32)
    parse.set_mov_status(False, 15).set_tx_link()
    frame = SMConfig().set_set_pins(27, 5).set_out_pins(0, 4).set_jmp_pin(30)
    frame.set_out_shift(True, False, 24).set_in_shift(False, False, 32)
    frame.set_mov_status(False, 15).set_tx_link()
    for c in (parse, frame):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(0, sample)
    host.sm_init(1, units, p["units"].public["good"])
    host.sm_init(2, parse, 1)
    host.sm_init(3, frame)
    bus.write(R.INTE, 1 << 3)                                   # the interrupt pin: a word from machine 3
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


# ------------------------------------------------------------------ bytes

def coded_pairs(t):
    """The byte `t` as the sheet's runs, a pair of bits for each data bit, the first one on top."""
    text, value = format(t, "08b"), 0
    while text:
        q = len(text) - len(text.lstrip(text[0]))
        for i in range(q):
            value = value << 2 | (3 if i > 5 else 1 if text[0] == "0" else 2)
        text = text[q:]
    return value


PAIRS = [coded_pairs(t) for t in range(256)]
BYTE = {v: t for t, v in enumerate(PAIRS)}
FIRST_LAST = [sum((v >> 14 - 2 * i & 3) << 2 * i for i in range(8)) for v in PAIRS]


CLOSED = {0: 0x15555557, 2: 0x3FFFFFFF}        # what machine 3 says of the closing masks 5 and 9


def check(x, d):
    c = 193 - 11 * d
    for j, a in enumerate(x):
        c = (c * 5 ^ (a + j * 17) ^ c // 8) & 255
    return c


def edit(records, piece, sign):
    """Append, replace or extend. False if the frame is dead."""
    if not piece:
        return False                    # an empty record
    if piece >> 16:
        piece = None                    # more than a byte, or damaged: it can still be replaced
    if sign == 2:
        records.append(piece)
        return True
    if not records:
        return False
    if sign == 0:                       # two parts of a byte
        old = records[-1]
        if old is not None and piece is not None:
            bits = piece.bit_length() + 1 & ~1
            if old & 3 == piece >> bits - 2 or (old << bits | piece) >> 16:
                piece = None            # one run in two parts is no code
            else:
                piece |= old << bits
        else:
            piece = None
    records[-1] = piece
    return True


def payload(records, d):
    """The bytes of a frame, or None if it is not valid."""
    if not 2 <= len(records) <= 33:
        return None
    data, before = [], 0
    for j, piece in enumerate(records):
        t = BYTE.get(piece)
        if t is None:
            return None
        before = t ^ 85 * ((j + 2 * d + before // 16) % 4)
        data.append(before)
    return data[:-1] if check(data[:-1], d) == data[-1] else None


def answer_words(y, x):
    """The answer to the request x, a word for each record."""
    data, before, words = [*y, check(y, 1)], 0, []
    for j, b in enumerate(data):
        t = b ^ 85 * ((j + 2 + before // 16) % 4)
        before = b
        h = x[0] >> j % 8
        zero, one, long = (1 + (m - 1 + h) % 14 for m in (5, 10, 9))
        words.append(one | zero << 4 | FIRST_LAST[t] << 8 | int(format(long, "04b")[::-1], 2) << 28)
    words[-1] |= 10 << 24
    return words


class Device:
    def __init__(self):
        self.s, self.z = [9, 20, 111], None

    def request(self, x):
        s, y = self.s, []
        for a in x:
            u = a + s[0] - s[1] + s[2] & 255
            y.append(u)
            s = [a, s[0], u]
        self.s, self.z = s, [x[-1] + y[-1] & 255 ^ y[0]]
        return y

    def receipt(self, z):
        if z == self.z:
            k = z[0] % 3
            self.s = self.s[k:] + self.s[:k]
            self.s[0] ^= z[0]
        self.z = None


def words_from(desk):
    """The words of machine 3, one after the other. Only when they come faster than they are read
    (many short pieces) it takes several at once. The queue then gives 0 for a word that is not
    there; a real 0, an empty first piece, can only follow the sign that begins a frame."""
    host, rxf, n, inside = desk.host, R.sm_reg(3, R.SM_RXF), 1, False
    while True:
        while not desk.interrupt():
            desk.run(1)
            n = 1
        words = host.bus.read_stream(rxf, n if inside else 1)
        words = words[:1] + [w for w in words[1:] if w]
        for word in words:
            inside = word & 3 != 3
            yield word
        n = min(3, len(words) + 1)


def serve(desk):
    host, device = desk.host, Device()
    txf = R.sm_reg(3, R.SM_TXF)
    records, d, inside, alive = [], 0, False, False
    for word in words_from(desk):
        if word & 3 != 3:                   # a record
            alive = alive and edit(records, word >> 2, word & 3) and (d == 0 or word & 3 == 2)
        elif not inside:                    # a frame begins
            records, d, inside, alive = [], 2 if word == 19 else 0, True, word in (7, 19)
        elif word == 0xFFFFFFFF:            # the frame is dead: machine 3 needs no verdict
            inside = False
        else:                               # closed: machine 3 waits for the verdict
            inside = False
            x = payload(records, d) if alive and word == CLOSED[d] else None
            if d or x is None:
                host.put(3, 0)
                if x is not None:
                    device.receipt(x)
                continue
            words = [2, *answer_words(device.request(x), x)]
            host.bus.write_stream(txf, words[:4])
            for w in words[4:]:             # a record takes 225 clocks, this 220 and the queue is full
                while not host.bus.poll() & 0x80:
                    pass
                host.put(3, w)
