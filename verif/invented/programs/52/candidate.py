"""Clover Bay, the device. The chip measures and judges every wire change and turns each
record of runs into one byte; the processor calculates with bytes.

Machine 0  track   follows the four wires, says when the mask changed and whether the run
                   before it had a legal length
Machine 1  hash    feeds the runs of one record into the CRC unit (one start bit, the mask, one
                   more bit for each further unit) and hands the remainder to machine 2
Machine 2  names   looks the remainder up in the store: which byte has these runs?
Machine 3  frame   idle time, leader, gap, delimiters, and every wire change of the answer.
                   It has five pages of program in the upper half of the store.

What the processor gets is one word for each record, (2 - kind of delimiter) << 9 | name, and
one at the end of a frame, 3 << 9 | name. The names are

    0      runs that are no byte, or a run of illegal length among them
    1-256  the byte u of the sheet, 1 + ((b + 37 * r) & 255)
    257    not a record: the closing mask of a request, held as long as it must be
    258    the same for a receipt
    259    a delimiter with no runs before it

All numbers of clocks are at 48 MHz. "p" is the clock in which a program reads a new mask.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

TRACK, HASH, NAMES, FRAME = range(4)

# IRQ flags: 0 a new mask (track to hash), 1 the run before it was illegal, 2 the remainder comes
# now (hash to names), 4 the name, please (frame to names), 6 all wires went high inside a frame
# (hash to frame), 7 the next idle is the gap (frame to hash).
# Pin 26 reads 1 while all wires are low, pin 30 while all are high.
SOURCE = """
.program track              ; machine 0. ISR is 0 or all ones: the place to go on at is 0 or 31
a0: mov osr, pins           ; p + 10, 25, 39, 54, 68, ...: the mask must still be the same
    out x, 4
    jmp x!=y bad
    mov osr, pins
    out x, 4
    jmp x!=y edge
    mov osr, pins
    out x, 4
    jmp x!=y edge
    mov osr, pins           ; p + 19, 34, 48, 63, 77, ...: the latest legal change
    out x, 4
    jmp x!=y edge
    mov isr, ~isr           ; a unit is 15 clocks and 14 in turn
    mov pc, isr
edge:                       ; p + 3: the run that ended had 1, 2, 3, ... units
    irq set 0
    mov y, x
    mov isr, null [3]
    jmp a0
bad:                        ; it had not
    irq set 0
    irq set 1
    mov y, x
    mov isr, null [2]
    jmp a0
hold:                       ; a delimiter: machine 3 measures it. Its end is at c
    wait 0 gpio 26
    mov osr, pins
    out y, 4
    mov isr, null [5]
    jmp a0                  ; c + 11, as if p were c + 1
.origin_late
    jmp !y hold

.program hash               ; machine 1. Y = 15
.wrap_target
run:
    wait 1 irq 0            ; the timeout leaves for more
    mov osr, pins
    out x, 4
    out null, 13
    out null, 1             ; flag 1 into the CRC. Nothing goes in while it is off
    jmp !x done             ; all low: a delimiter
    mov osr, x
    jmp x!=y feed
    mov x, status           ; all high. Flag 7?
    jmp !x ended
    irq clear 7             ; the gap after the leader
    set pins, 0             ; CRC off: a new record
    jmp run
public more:                ; one unit longer: a 1, every 14 clocks
    in y, 1
    out null, 7             ; counts: this queue register is empty at the fourth,
    jmp !osre run           ; and then a unit is 15 clocks
    jmp run
ended:                      ; the end of a frame
    irq set 6 [ENDED_D]
done:
    set pins, 3 [DONE_D]    ; machine 2 still gives away the name before this one
    irq set 2
    set x, 26 [2]
d:  out null, 1
    jmp x-- d
    set pins, 0             ; CRC off: a new record
f:  jmp pin f               ; until the delimiter ends
    mov osr, pins [FIRST_D] ; machine 0 does not tell of this change
feed:
    set pins, 1             ; CRC on
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    irq clear 1
.wrap

.program names              ; machine 2, in step with machine 1
.wrap_target
    wait 1 irq 4            ; machine 3 wants the last name
    set pins, 5             ; the second CRC unit makes pin 29 of the bits
    set x, 8
t:  out null, 1
    jmp x-- t
    set pins, 4
    wait 1 irq 2
    set x, 26
s:  in pins, 1              ; pin 25: the CRC's top bit
    jmp x-- s
    mov osr, isr
    out y, 7                ; the check
    out x, 10               ; the second place
    out isr, 10             ; the first place
    push
    in x, 10
    pull
    out x, 7
    jmp x!=y second
    jmp tell
second:
    push
    pull
    out x, 7
    jmp x!=y none
    jmp tell
none:
    mov osr, null
tell:
    mov isr, null
.wrap

.program body               ; machine 3, page 0
    irq set 7 [31]
    irq clear 2 [28]        ; flag 6 stays: it tells of a leader with a pause in it
    mov osr, pins           ; s + 168 to 171: the leader's mask must still be there
    out null, 3
    out x, 4
    jmp x!=y late
    wait 1 gpio 30          ; and be gone in time
    set y, 0 [GAP_D]
    wait 1 gpio 30          ; the gap must not be short
on: wait 0 gpio 30          ; nor long. Nothing must follow a delimiter but a run
m:  jmp pin all
    mov x, status           ; flag 6: idle
    jmp !x m
all:                        ; a delimiter, or the end. Fetch the name of the record before the last
    irq set 4 [TELL_D]
    in y, 2                 ; and tell what delimiter that record had
    set x, 8
b3: in pins, 1
    jmp x-- b3
    set x, ALL_X
b2: jmp pin b1
    jmp late
b1: jmp x-- b2 [1]
    set y, 2
kind:
    wait 1 gpio 26          ; 96, 111, 126 clocks: still there
    set x, 4 [1]
pl: jmp pin pm
    jmp on
pm: jmp x-- pl              ; to 107, 122, 137
    jmp y-- kind [1]
.origin_late
late:
    set pins, TURN

.program turn               ; page 1: the frame is over, whatever it was
    wait 1 gpio 30
t1: mov osr, ~y             ; Y is 11 or 14: it was still the header, and the wires may
    out null, 3             ; have been idle for longer than usual
    set y, 3
    irq set 4 [TELL_D]      ; the name of what the frame ended with
    in y, 2
    set x, 8
t3: in pins, 1
    jmp x-- t3
    irq set 2               ; machine 2 waits for flag 4 again when nobody has asked
    set x, 1
    mov isr, x
    out x, 1
    in x, 1
    set x, TURN_F
    in x, 4
    mov x, isr
    mov isr, null
    mov osr, null
    out null, 32
    set y, 0
    set pins, IDLE
busy:                       ; not even idle
    mov y, null
    jmp t1
.origin_late
late:
    jmp busy

.program rest               ; page 2: no receipt came
    mov osr, null
    out null, 32
    set x, REST_X
    mov isr, x
    set x, REST_F [REST_D]
    in x, 3
    mov x, isr
    mov isr, null
    set y, 0
    set pins, IDLE

.program idle               ; page 3. Y = 0 until 22 us of idle have passed, then 14
    jmp w
low:                        ; somebody talks: count from the next idle on
    set x, FULL_X
    mov isr, x
    set x, FULL_F
    in x, 3
    mov x, isr
    mov isr, null
    wait 1 gpio 30 
w:  wait 0 gpio 30 [LEAD_D]
    jmp !y low              ; too early: not for us
    mov osr, pins
    out null, 3
    out x, 4
    jmp x!=y wrong
    set pins, BODY
wrong:
    mov osr, null           ; no answer waits in this queue register
    out null, 32
    set y, 0
    jmp low
u:  jmp !osre go            ; the processor has an answer
    jmp x-- w
    irq clear 6
    set y, 14               ; the wires A B C D of the leader A, 0 is low
    jmp w
go: set x, 2
    mov pindirs, x [31]     ; the leader B, 177 clocks: the next page ends it
    nop [31]
    nop [LEAD_B]
    set pins, SEND
.origin_late
late:
    jmp !y u                ; else to the top, which goes to w

.program send               ; page 4
    mov pindirs, null [29]  ; the gap, 31 clocks
    out y, 8                ; the number of records less one
run:                        ; a unit is 15 clocks
    out pindirs, 4 [10]
    out x, 3
v:  jmp !x vd
    jmp x-- v [13]
vd: out x, 1
    jmp !x run
    mov pindirs, ~null [31] ; the delimiter, 104, and 105 the last time
    set x, 1 [6]
s2: jmp x-- s2 [31]
    jmp y-- run
    set x, 10               ; the closing mask, 204
    mov pindirs, x [31]
    set x, 4 [11]
s3: jmp x-- s3 [31]
    mov pindirs, null [31]
    irq clear 6 [WAIT_D]
    set x, WAIT_X
    mov isr, x
    in null, 1
    mov x, isr
    mov isr, null
    set y, 11               ; the leader C
    wait 1 gpio 30          ; the receipt must not come early
w1: wait 0 gpio 30 [LEAD_E]
    set pins, BODY
none:
    jmp x-- w1
    set pins, REST
.origin_late
late:
    jmp none
"""
PAGES = "body turn rest idle send".split()
LATE = 31                       # where a timeout of machine 3 goes, on every page
NUMBERS = dict(BODY=0, TURN=1, REST=2, IDLE=3, SEND=4,
               LEAD_D=1, LEAD_E=6, ENDED_D=24, DONE_D=19, ALL_X=22, GAP_D=24, TELL_D=3,
               TURN_F=11, REST_X=2, REST_F=1, REST_D=5,
               FULL_X=10, FULL_F=5, WAIT_X=25, WAIT_D=3, LEAD_B=12, FIRST_D=8)
TIMEOUT = 9                     # clocks machine 3 waits before it leaves
UNIT = 11                       # clocks machine 1 waits before it counts one more unit
POLY = 0x04C11DB7

CLOSE_REQUEST, CLOSE_RECEIPT, EMPTY = 257, 258, 259


def programs():
    """The machine programs. .origin_late fills a page up to the place of the timeout."""
    text = SOURCE
    for name, value in sorted(NUMBERS.items(), key=lambda item: -len(item[0])):
        text = text.replace(name, str(value))
    parts, result = text.split(".program ")[1:], {}
    for part in parts:
        head, mark, tail = part.partition(".origin_late\n")
        if mark:
            lines = [ln.split(";")[0].strip() for ln in head.splitlines()[1:]]
            count = sum(1 for ln in lines if ln and not ln.endswith(":") and not ln.startswith("."))
            if count > LATE:
                raise ValueError("page %s is too long: %d" % (head.split()[0], count))
            part = head + "    nop\n" * (LATE - count) + tail
        result[part.split()[0]] = assemble(".program " + part)[part.split()[0]]
    return result


# ---- the table of machine 2 --------------------------------------------------------------
def runs(u):
    """The runs of one coded byte, as the sheet has them."""
    h, i, w = 257, 0, []
    while u:
        q, v = divmod(h, u)
        w += [(13 + j % 2, 2) for j in range((q - 1) // 36)]
        w.append((1 + 6 * (i % 2) + (q - 1) % 6, 1 + (q - 1) // 6 % 6))
        h, u, i = u, v, i + 1
    return w


def remainder(w):
    """What machine 1 leaves in the CRC unit after these runs."""
    bits = []
    for j, (mask, k) in enumerate(w):
        bits += [0] * (j > 0) + [~mask >> i & 1 for i in range(4)] + [1] * (k - 1)
    crc = 0xFFFFFFFF
    for b in bits + [0] * bool(w):
        crc = crc << 1 & 0xFFFFFFFF ^ (POLY if crc >> 31 ^ b else 0)
    return crc


def places(crc):
    """27 bits, first bit on top: the first place, the second place, the check."""
    top = crc >> 5
    return top >> 17, top >> 7 & 1023, top & 127


def table():
    words = {u: runs(u) for u in range(1, 257)}
    words[CLOSE_REQUEST], words[CLOSE_RECEIPT], words[EMPTY] = [(5, 14)], [(9, 14)], []
    keys = {name: places(remainder(w)) for name, w in words.items()}
    if len(set(keys.values())) != len(keys):
        raise ValueError("two records with one remainder")
    where = {}
    for name in keys:                               # each name has two places: move until all fit
        move, side = name, 0
        for _ in range(500):
            place = keys[move][side]
            where[place], move = move, where.get(place)
            if move is None:
                break
            side = int(keys[move][0] == place)
        else:
            raise ValueError("the table does not fit")
    out = [127] * 1024
    for place in range(1024):
        name = where.get(place)
        if name is None:
            out[place] = 0                          # a free word: name 0
            continue
        # nine bits, sent lowest first; pin 29 shows the parity of the bits so far
        coded, before = 0, 0
        for i in range(9):
            bit = name >> 8 - i & 1
            coded |= (bit ^ before) << i
            before = bit
        out[place] = keys[name][2] | coded << 7
    for name, (first, second, check) in keys.items():
        # the first place is asked first: a free word there must not have this check
        if where.get(first) is None and out[first] & 127 == check:
            out[first] = check ^ 1                  # an empty word with this check
    for name, (first, second, check) in keys.items():
        found = out[first] if out[first] & 127 == check else out[second]
        if found & 127 != check or where.get(first if out[first] & 127 == check else second) != name:
            raise ValueError("a name is not found")
    return out


# ---- the sheet's calculations ----------------------------------------------------------------
def pack(x, d):
    c = 77 + 21 * d
    for j, a in enumerate(x):
        c = (c * 23 + (j + 1) * (a ^ c) + (a >> 4)) % 251
    return x[1::2] + [c] + x[::2]


def shift(p, j, d):
    return 37 * ((p // 32 + 3 * j + 2 * d) % 4)


def decode(records, d):
    """records: names in their final order. The payload, or None."""
    if not 2 <= len(records) <= 33:
        return None
    coded, p = [], 0
    for j, u in enumerate(records):
        if not 1 <= u <= 256:
            return None
        p = u - 1 - shift(p, j, d) & 255
        coded.append(p)
    n = len(coded) - 1
    x = [0] * n
    x[1::2], x[::2] = coded[:n // 2], coded[n // 2 + 1:]
    return x if pack(x, d) == coded else None


def answer_words(y, x):
    """The answer as symbols, a byte each: number of the mask, width less one, last of its record.
    Leader, gap, delimiters and closing mask are the chip's own."""
    out, p = [len(y)], 0                            # len(y) + 1 records
    for j, b in enumerate(pack(y, 1)):
        turn = x[j % len(x)] + x[(j + 1) % len(x)]
        w = SYMBOLS[1 + (b + shift(p, j, 1) & 255)]
        out += [1 + (m - 1 + turn) % 14 | k - 1 << 4 for m, k in w]
        out[-1] |= 128
        p = b
    out += [0] * (-len(out) % 4)
    return [int.from_bytes(bytes(out[i:i + 4]), "little") for i in range(0, len(out), 4)]


def little(before, word):
    """Four symbols of at most eight units, and no delimiter before or between them?"""
    symbols = word.to_bytes(4, "little")
    return not before >> 31 and not any(b & 128 for b in symbols[:3]) and sum((b >> 4 & 7) + 1 for b in symbols) <= 8


SYMBOLS = {u: runs(u) for u in range(1, 257)}


class Exchange:
    """Everything the processor remembers."""

    def __init__(self):
        self.s = [3, 2, 7, 19]
        self.records, self.broken, self.want = [], False, None
        self.first, self.repaired = True, False

    def record(self, kind, name):
        """kind 0, 1, 2 for a delimiter of 7, 8, 9 units"""
        if self.first:                              # the first word of a frame names nothing
            self.first = False
            return
        r = self.records
        self.repaired |= kind > 0
        if name == EMPTY or kind > len(r):
            self.broken = True
        elif kind == 0:
            r.append(name)
        elif kind == 1:
            r[-1] = name
        else:
            r[-2:] = [name, r[-2]]

    def end(self, name):
        """The frame is over. The words of the answer, or None for silence."""
        records, broken, want = self.records, self.broken, self.want
        repaired = self.repaired
        self.records, self.broken, self.want = [], False, None
        self.first, self.repaired = True, False
        if broken:
            return None
        if name == CLOSE_RECEIPT and want is not None:
            z = decode(records, 2)
            if z == want and not repaired:          # only a request may be repaired
                k = z[0] % 4
                self.s = self.s[k:] + self.s[:k]
                self.s[0] ^= z[0]
            return None
        if name != CLOSE_REQUEST:
            return None
        x = decode(records, 0)
        if x is None:
            return None
        s, y = self.s, []
        for a in x:
            i = (a + s[2]) % 4
            u = s[i]
            y.append(a + u - s[0] & 255)
            s[i] = (u + a + s[i - 1] + 1) % 253
        self.want = [x[0] ^ (y[-1] + len(y) & 255)]
        return answer_words(y, x)


# ---- the chip ----------------------------------------------------------------------------------
def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = programs()
    host.store_write(0, table())
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    for sm, name in enumerate(("track", "hash", "names", "idle")):
        host.load_program(p[name], sm)
    host.pin_match({0: 0, 1: 0, 2: 0, 3: 0})
    host.pin_match({0: 1, 1: 1, 2: 1, 3: 1}, second=True)
    host.crc_config(0, 32, POLY, init_ones=True)
    host.crc_config(1, 1, 1)
    host.crc_route(1 << NAMES)

    track = SMConfig().set_in_pins(0).set_out_shift(True, False, 32)
    hashing = SMConfig.for_program(p["hash"]).set_in_pins(0).set_out_shift(True, False, 32).set_jmp_pin(26).set_status_irq(7)
    hashing.set_set_pins(24, 3).set_crc()
    hashing.set_watchdog_ticks(p["hash"].public["more"], UNIT)
    names = SMConfig.for_program(p["names"]).set_in_pins(25).set_out_shift(True, False, 32)
    names.set_in_shift(False, False, 32).set_set_pins(24, 3).set_crc()
    frame = SMConfig().set_in_pins(29).set_jmp_pin(26).set_out_pins(0, 4).set_set_pins(27, 5)
    frame.set_in_shift(False, True, 11).set_out_shift(True, True, 32)
    frame.set_watchdog_ticks(LATE, TIMEOUT).set_status_irq(6)
    frame.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(TRACK, track)
    host.sm_init(HASH, hashing)
    host.sm_init(NAMES, names)
    host.sm_init(FRAME, frame)
    host.sm_set_pins(FRAME, 0, 15)
    host.sm_exec(TRACK, isa.encode_set(isa.SET_Y, 15))
    host.sm_exec(HASH, isa.encode_set(isa.SET_Y, 15))
    host.sm_exec(FRAME, isa.encode_set(isa.SET_Y, 0))
    host.sm_exec(FRAME, isa.encode_set(isa.SET_X, NUMBERS["FULL_X"]))
    host.sm_exec(FRAME, isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_X))
    host.sm_exec(FRAME, isa.encode_set(isa.SET_X, NUMBERS["FULL_F"]))
    host.sm_exec(FRAME, isa.encode_in(isa.SRC_X, 3))
    host.sm_exec(FRAME, isa.encode_mov(isa.MOVD_X, 0, isa.SRC_ISR))
    host.sm_exec(FRAME, isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_NULL))
    host.look_up(NAMES)
    bus.write(R.INTE, READ)
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


READ, WRITE = 1 << FRAME, 1 << 4 + FRAME        # the interrupt pin: a word is waiting, or there is room


def serve(desk):
    bus, talk = desk.host.bus, Exchange()
    rxf, txf = R.sm_reg(FRAME, R.SM_RXF), R.sm_reg(FRAME, R.SM_TXF)
    while True:
        while not desk.interrupt():
            desk.run(1)
        low, high = bus.xfer_nibble(bytes([rxf, 0, 0]))[1:]     # the lower half of a word is enough
        kind, name = (low | high << 8) >> 9 & 3, (low | high << 8) & 511
        if kind < 3:
            talk.record(2 - kind, name)
            continue
        words = talk.end(name)
        if words is None:
            continue
        bus.write_stream(txf, words[:5])            # the queue holds four and the machine takes one
        sent = 5
        if sent < len(words):
            bus.write(R.INTE, WRITE)
            while sent < len(words):
                while not desk.interrupt():
                    desk.run(1)
                # There is room for one word. A second one may follow in the same transaction
                # if the machine works on a word that is used up before that one arrives.
                n = 2 if little(words[sent - 5], words[sent - 4]) else 1
                bus.write_stream(txf, words[sent:sent + n])
                sent += n
            bus.write(R.INTE, READ)
