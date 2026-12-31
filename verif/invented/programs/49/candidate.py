"""Birch Delta, the device. Program number 49.

The chip finds the frames, measures every run, turns runs into bytes and bytes into runs and
makes every wire change. The processor gets bytes and signs, keeps the records of a frame in a
list, calculates check, state and answer, and hands back bytes.

Machine 0  change   samples the four wires every 2 clocks and passes on each new mask
Machine 1  width    measures each run in steps of 2 clocks: which k, and inside its limits or not
Machine 2  grammar  idle, leader, gap, records, close; and hands the answer's bytes on
Machine 3  code     looks up the runs of a byte in the store: runs to a byte, a byte to runs

Machines 2 and 3 change pages of the store. The masks are used as the pins show them, so a
"raw" mask is 15 minus the mask of the sheet. A clock is 20.83 ns.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

# pages of the upper half of the store
PAGE = dict(DEAD=0, ARMED=1, BODYQ=2, ENDQ=3, RECEIPT=4, BODYR=5, ENDR=6, READ=8, SEND=9)
# IRQ flags: WANT "machine 3 takes a word", OURS "the wires are ours", MOVED "a mask has changed"
FLAG = dict(WANT=1, OURS=2, MOVED=4)
QUIET = 477         # clocks of the watchdog of machine 2: a receipt after 12.45 us is too late

# A leader and the gap after it, in the pages ARMED and RECEIPT
HEAD = """
    pull
    out null, 22
    out x, 4
    set y, 8                ; 12 U long: a leader
    jmp x!=y dead
    out null, 2
    out x, 4
    set y, 15
    jmp x!=y dead           ; idle must follow
    mov isr, ~null
    set y, {start}
    in y, 5                 ; the sign "a frame has started"
    wait 1 irq WANT
    push
    irq clear MOVED
    wait 1 irq MOVED        ; the watchdog leaves from here if the wires stay released
    pull
    out null, 22
    out x, 6
    set y, 8                ; 2 U long, inside the limits: the gap
    jmp x!=y dead
    out x, 4
    set pins, {body}
dead:
    set pins, DEAD
"""

BODY = """
again:                      ; X: the raw mask of the run that has just begun
    mov isr, ~null
    in x, 4
    pull                    ; it is over: which k (4), limits (2), the next mask (4)
    out null, 22
    jmp !x limit
    out y, 3                ; k without its lowest bit is the digit (value % 3)
    in y, 3
    out x, 1
    in x, 1
    out x, 2
    jmp !x good
    set y, 4                ; outside the limits: a damaged run
good:
    in y, 3
onward:
    out x, 4
    set y, 15
    jmp x!=y tell
    set pins, {end}         ; the wires are released: was that the end?
limit:                      ; mask 15, a delimiter
    out y, 4
    in y, 4
    out x, 1
    out null, 1
    jmp !x whole
    set x, 11               ; k = 9 has wider limits than the others
    jmp x!=y wrong
whole:
    in y, 2
    in null, 1
    jmp onward
wrong:
    set y, 5
    jmp good
tell:
    wait 1 irq WANT
    push
    jmp again
"""

# Was the last run the closing mask, 14 U long? ISR holds it as BODY left it.
CLOSED = """
    mov osr, isr
    out null, 21
    out x, 8
    mov isr, null
    set y, {high}
    in y, 5
    set y, 6
    in y, 3
    mov y, isr
    jmp x!=y dead
"""

SOURCE = """
.program change             ; machine 0
    wait 0 irq OURS         ; our own answer is not for us
    mov x, pins
    mov isr, x
    push
    irq set MOVED
    mov y, x
public loop:
    mov x, pins
    jmp x!=y 0

.program width              ; machine 1. One look at the queue every 2 clocks, 7 looks to a U
.wrap_target
first:                      ; Y names k: 3 to 0 are 1 to 4, then 15, 14 ... are 5, 6 ...
    jmp !osre early         ; too early even for the long ones
    set x, 3
a:  jmp !osre fits          ; 4 looks: the limits of a run
    jmp x-- a
    jmp !osre wide          ; only the longer ones may reach this look
    nop
    jmp !osre bad
    jmp y-- first
    jmp !osre bad           ; 1 look more after k = 4, as U is 7.3 looks
    set y, 15
.wrap
fits:
    in y, 4
    in null, 2
    jmp over [1]
wide:
    in y, 4
    set x, 1
    jmp put
early:
    in null, 4              ; no k at all
    jmp none
bad:
    in y, 4 [1]
none:
    set x, 2
put:
    in x, 2
over:
    in osr, 4               ; the mask that has just begun
    push
    out null, 32
    set y, 3
    jmp first [2]

.program dead               ; machine 2: wait until nothing has changed for a while
    irq clear MOVED [15]    ; what has changed before does not count
    set x, 0                ; on the way here some time has passed: one period is enough
again:
    pull noblock            ; as many words as the two queues can hold
    pull noblock
    pull noblock
    pull noblock
    pull noblock
    pull noblock
    pull noblock
    pull noblock
public quiet:
    wait 1 irq MOVED [15]   ; the watchdog leaves from here
    set x, 1                ; after a change two periods, 20 us
    jmp again
.program armed
    pull
    out null, 28
    out x, 4
    set y, 14               ; mask 1
    jmp x!=y dead
""" + HEAD.format(start=9, body="BODYQ") + """
.program receipt
again:
    wait 1 irq MOVED [15]
    pull noblock
    out null, 28
    out x, 4
    set y, 11               ; mask 4
    jmp x!=y again
""" + HEAD.format(start=10, body="BODYR") + """
.program bodyq
""" + BODY.format(end="ENDQ") + """
.program bodyr
""" + BODY.format(end="ENDR") + """
.program endq
""" + CLOSED.format(high=20) + """ ; mask 5
    mov isr, ~null
    wait 1 irq WANT
    push                    ; the sign "a request has ended"
    irq set OURS
    set y, 15
w:  jmp y-- w
    push                    ; a word for SEND to throw away
hand:                       ; from now on hand on what the processor writes: turn (6), start (10)
    wait 1 irq WANT
    pull
    out isr, 16
    in y, 10                ; its top bit is 1 after the leader's word only: the gap comes first
    in null, 6
    push
    out y, 16               ; the queue gives each word twice
    jmp !y done             ; 0: the end
    jmp hand
done:
    irq clear OURS
    set pins, RECEIPT
dead:
    set pins, DEAD
.program endr
""" + CLOSED.format(high=12) + """ ; mask 9
    mov isr, ~null
    set y, 7
    in y, 4
    wait 1 irq WANT
    push                    ; the sign "a receipt has ended"
dead:
    set pins, DEAD

.program read               ; machine 3: runs to a byte
.side_set 1 opt             ; the strobe for the processor
again:                      ; Y: the terms seen so far, a 1 for each, under a leading 1
    irq set WANT
    pull
    out isr, 29             ; mask and k: ask the store
    push
    out pins, 3     side 1  ; the digit, or a sign
    pull
    mov isr, y
    out exec, 16            ; the store answers with an instruction: skip the terms that were not
public back:                ; chosen, or go to "limit", or start afresh, or change the page
    out null, 8
    out pins, 3     side 0  ; which group of masks it was
    in status, 1
    mov y, isr
    jmp again
public limit:               ; a delimiter: make the byte
    mov osr, y      side 0
    out null, 19
s:  out y, 1
    jmp !y s
    out isr, 6              ; the terms 233 to 21
    push
    out isr, 6              ; the terms 13 to 1
    push
    pull
    mov y, osr
    pull
    out x, 5
a:  jmp y-- b               ; the sum
b:  jmp x-- a
    mov osr, ::y
    out pins, 3     side 1  ; the byte, inverted
    out pins, 3     side 0
    out pins, 3     side 1
    set y, 1        side 0

.program send               ; machine 3: bytes to runs. Every run of the answer is 14 k + 3 clocks
.side_set 1 opt
.define N 7
fetch:
    irq set WANT    side 0
    pull                    ; not needed
    pull                    ; turn of the masks (6), where the runs start (10), "gap first" (1)
    out x, 6
    jmp !x stop
    out isr, 10
    push
    set y, N
d:  jmp y-- d       [7]
    out y, 1
    jmp !y run      [7]
    mov pindirs, null [7]   ; the gap
    nop [7]
    nop [1]
run:                        ; OSR: where the next run is (9), k (3), its mask (4)
    pull
    in x, 6
    in osr, 4
    push                    ; ask for the turned mask
    in osr, 1
    out y, 9
    in y, 9
    push [1]                ; ask for the run after this
    out y, 3 [1]
    pull
    out null, 4
    out pindirs, 24         ; here a run begins
    jmp !y fetch
k:  jmp y-- l
l:  jmp !y run
    nop [5]
    jmp k [5]
stop:
    set pins, READ
"""

FIB = [1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233]
STORE = {}          # the tables, filled in by tables()
LEAD = CLOSE = 0    # where the runs of the leader and of the closing mask start


def terms(u, h=12):
    """The skips and remainders of the sheet's code for u."""
    out = []
    for i in range(h - 1, -1, -1):
        if u >= FIB[i]:
            u -= FIB[i]
            out.append((h - i - 1, u))
            h = i
    return out


def tables(read):
    """1,024 words. 0: sums of terms. 256: first run of each byte. 768: masks and k."""
    global LEAD, CLOSE
    st = STORE
    st.clear()
    # The sum of the terms in z, highest first: 233 to 21 in the low bits, 13 to 1 in the high ones.
    # A z that no byte has gets a sum that needs another number of terms than z has.
    def parts(z):
        high = [FIB[11 - i] for i in range(6) if z >> 5 - i & 1]
        low = [FIB[5 - i] for i in range(6) if z >> 5 - i & 1]
        return high, low

    def count(u):
        return len(terms((u - 1) % 256 + 1))
    fine = [z & z << 1 == 0 for z in range(64)]
    fine_high = [f and sum(parts(z)[0]) <= 256 for z, f in enumerate(fine)]
    lows = [(sum(low), len(low)) for z in range(64) if fine[z] for low in [parts(z)[1]]]
    highs = [(sum(high), len(high)) for z in range(64) if fine_high[z] for high in [parts(z)[0]]]
    for z in range(64):
        (high, low), n = parts(z), bin(z).count("1")
        a = sum(high) if fine_high[z] else next(
            a for a in range(256) if all(count(a + b) != n + m for b, m in lows))
        b = sum(low) if fine[z] else next(
            b for b in range(32) if all(count(a + b) != n + m for a, m in highs))
        st[z] = b << 11 | (257 - a) % 256 | 256

    # The runs to send, as lists that share their ends: next (9), k (3), skip % 6 (3), half (1).
    # The half of the store of the next run also says which group of masks it is from.
    free = [iter(range(64, 256)), iter(range(512, 768))]
    limit = [next(free[0]), next(free[1])]                  # the delimiter ends each list
    for a in limit:
        st[a] = 7 << 1 | 1                                  # k = 0: fetch the next byte
    seen = {}

    def entry(u, h, odd):
        skip = next(h - 1 - i for i in range(h - 1, -1, -1) if u >= FIB[i])
        i = h - 1 - skip
        rest, half = u - FIB[i], 1 - odd
        if not rest:
            follow = limit[half]
        else:
            key = rest, i, half
            if key not in seen:
                seen[key] = next(free[half])
                st[seen[key]] = entry(rest, i, half)
            follow = seen[key]
        k = 1 + skip // 6 + 2 * (rest % 3)
        return (follow & 511) << 7 | k << 4 | (skip % 6) << 1 | half

    for v in range(256):
        st[256 + v] = entry(v + 1, 12, 0)
    # The leader: five times 17 clocks and 89 in "fetch", 174 in all. The close: 101 + 101.
    chain = [next(free[1])] + [next(free[0]) for _ in range(5)]
    for a, follow, k in zip(chain, chain[1:] + [0], (1, 1, 1, 1, 1, 0)):
        st[a] = (follow & 511) << 7 | k << 4 | 6 << 1 | 0
    LEAD = chain[0]
    chain = [next(free[1]) for _ in range(3)]
    for a, follow in zip(chain, chain[1:]):
        st[a] = (follow & 511) << 7 | 7 << 4 | 6 << 1 | 1
    st[chain[2]] = 7 << 1 | 0
    CLOSE = chain[0]

    # Reading: 768 + 16 * raw mask + k gives the instruction for machine 3.
    # Its bits 7 to 5 also go to the processor: 3 and 4 are the two groups of masks.
    back, delim = read.public["back"], read.public["limit"]
    for raw in range(16):
        for q in range(16):
            mask = 15 - raw
            if raw == 0:
                word = delim if q in (11, 12, 13) else 0x40E1           # k = 9, 8, 7, or a bad one
            elif raw == 15:                                             # signs of machine 2
                word = {13: 0xA0C3, 15: 0xE000 | PAGE["SEND"]}.get(q, 0x40C1)
            elif mask > 12:
                word = 0x4041 if q >> 1 == 1 else 0x4021            # never the same as the digit
            else:
                odd, skip = divmod(mask - 1, 6)
                if q in (0, 1, 2, 3, 14, 15):
                    skip += 6 * (~q & 1)
                word = (0x4080 if odd else 0x4060) | skip if skip else (0x0080 if odd else 0x0060) | back
            st[768 + 16 * raw + q] = word
    # Sending: 768 + 16 * turn + mask gives the turned mask, in bits that only make the
    # instruction above wait a little.
    for turn in range(14):
        for idx in range(16):
            mask = {12: 2, 13: 10, 14: 0, 15: 15}.get(idx)
            if mask is None:
                mask = 1 + ((idx >> 1) + 6 * (1 - (idx & 1)) + turn) % 14
            st[768 + 16 * turn + idx] |= mask << 8
    return [st.get(a, 0) for a in range(1024)]


def setup(desk):
    host, bus = desk.host, desk.host.bus
    names = "".join(".define %s %d\n" % item for item in (*PAGE.items(), *FLAG.items()))
    p = assemble(names + SOURCE)
    host.store_write(0, tables(p["read"]))
    host.store_banks(host=1, pages=1)
    for name, page in PAGE.items():
        host.store_page(page, p[name.lower()])
    way_out = [0xE000 | PAGE["ARMED"]]                      # where the watchdog leads: a new request may come
    for page in ("ARMED", "RECEIPT", "ENDQ"):
        host.store_write(PAGE[page] * 32 + 30, way_out)
    dead = p["dead"].instructions
    dead = dead + [0] * (30 - len(dead)) + [isa.encode_jmp(isa.JMP_X_DEC, p["dead"].public["quiet"])] + way_out
    host.store_write(PAGE["DEAD"] * 32, dead)
    host.load_program(p["change"], 0)
    host.load_program(p["width"], 1)
    host.load_program(dead, 2)
    host.load_program(p["read"], 3)
    host.pio_compat(outputs=False, pad_inputs=True)         # MOV from pins sees pads only, no flags

    change = SMConfig.for_program(p["change"]).set_in_pins(0)
    change.set_wrap(p["change"].public["loop"], 7)
    width = SMConfig.for_program(p["width"]).set_tx_link()
    width.set_in_shift(False, False, 32).set_out_shift(False, True, 32)
    grammar = SMConfig().set_set_pins(27, 5).set_tx_link()
    grammar.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    grammar.set_watchdog_ticks(30, QUIET).set_host_width(16)
    code = SMConfig().set_set_pins(27, 5).set_tx_link().set_sideset(2, True).set_sideset_pins(15)
    code.set_out_pins(12, 24)                               # 12 to 15, and 32 to 35, which are 0 to 3
    code.set_in_shift(False, False, 32).set_out_shift(False, False, 32).set_mov_status(False, 15)
    for c in (grammar, code):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(0, change, p["change"].public["loop"])
    for sm, c in ((1, width), (2, grammar), (3, code)):
        host.sm_init(sm, c)
    host.look_up(3)
    bus.write(R.SYSCFG, 1 << R.SYSCFG_HOSTNIB_W_LSB)
    bus.write(R.INTE, 1 << 6)                               # the interrupt pin: machine 2's queue has room
    host.enable_in_sync(15)


# ---- the processor: bytes only ---------------------------------------------------------------

DIGITS = [[u % 3 for _, u in terms(v + 1)] for v in range(256)]     # the check digits of each byte
DIGIT = {1: 0, 0: 1, 7: 2}                                          # as the chip names them
TURN = bytes(int("{:03b}".format(i)[::-1], 2) for i in range(8))    # three bits, reversed


def check(x, d):
    c = 229 - 51 * d
    for a in x:
        c = (c * 43 + (c ^ a) * 3 + bin(a).count("1")) % 251
    return c


def shift(j, d, p):
    return 57 * ((j + d + bin(p).count("1")) % 4)


def payload(coded, d):
    """The bytes behind the values of a frame, or None. A value is u - 1 of the sheet."""
    if coded is None or not 2 <= len(coded) <= 33 or None in coded:
        return None
    p, plain = 0, []
    for j, v in enumerate(coded):
        p = (v - shift(j, d, p)) & 255
        plain.append(p)
    x = plain[:0:-1]
    return x if check(x, d) == plain[0] else None


def execute(s, x):
    y = []
    for a in x:
        i = a >> 2 & 3
        y.append((a + sum(s) - s[i]) & 255)
        s[i] = ((s[i] << 1) ^ a ^ s[i - 1]) & 255
    return y


def commands(x, y):
    """The answer for machine 3: for each byte its value and by how much the masks are turned."""
    def word(turn, start):
        return (48 | turn) << 10 | start
    words, p, h = [word(0, LEAD)], 0, max(x)
    for j, b in enumerate([check(y, 1), *y[::-1]]):
        words.append(word((h + j) % 14, 256 + (b + shift(j, 1, p) & 255)))
        p = b
    return words + [word(0, CLOSE), 0]


class Ear:
    """Takes what the chip gives on pads 12 to 14, with a strobe on pad 15.

    For each run of a record the chip gives two signs: on the rising strobe the digit it has
    decoded (value % 3 after this term, or "damaged"), on the falling one the group of its mask.
    After a delimiter it gives the byte in three parts. Digit and group are the redundancy of
    the code: they are compared with what the byte asks for, like a check sum."""

    def __init__(self):
        self.strobe = self.sign = 0
        self.kind = None            # a delimiter: its byte follows in three parts
        self.parts = []
        self.runs = []              # of the unfinished record: (digit, group)
        self.frame = None           # the records, or None after an error that cannot be erased
        self.request = False        # only a request may replace records

    def record(self, value):
        runs, kind, self.runs, self.kind, self.parts = self.runs, self.kind, [], None, []
        if self.frame is None:
            return
        if not runs or kind == 5:   # an empty record, or a delimiter that was damaged
            self.frame = None
            return
        expected = [(digit, i % 2) for i, digit in enumerate(DIGITS[value])]
        record = value if runs == expected else None
        f = self.frame
        if kind == 2:               # k = 7
            f.append(record)
        elif not self.request:
            self.frame = None
        elif kind == 0 and f:       # k = 8
            f[-1] = record
        elif kind == 6 and len(f) > 1:      # k = 9
            f[-2:] = [record, f[-2]]
        else:
            self.frame = None

    def listen(self, strobe, data):
        """The strobe has changed. Returns "request" or "receipt" at the end of one."""
        if self.kind is not None:
            self.parts.append(TURN[data])
            if len(self.parts) == 3:
                a, b, c = self.parts
                self.record(~(a | b << 3 | c << 6) & 255)
            return None
        if strobe:
            self.sign = data
            return None
        sign = self.sign
        if data in (3, 4):
            self.runs.append((DIGIT.get(sign), data - 3))
        elif sign == data == 7:
            return "request"
        elif data == sign:
            self.kind = sign
        elif data == 6 and sign == 7:
            return "receipt"
        elif data == 6:
            self.runs, self.frame, self.request = [], [], sign == 1
        elif data == 7:             # mask 15 for a time that is no delimiter
            self.frame = None
        else:
            self.runs.append((None, None))
        return None

    def values(self):
        """The records of the frame that has just ended."""
        frame, self.frame = self.frame, None
        return frame if not self.runs else None


def serve(desk):
    host, bus, ear = desk.host, desk.host.bus, Ear()
    state, expected = [4, 6, 2, 7], None
    txf = R.sm_reg(2, R.SM_TXF)
    after_byte = False
    while True:
        desk.run(1)
        strobe = desk.flag(15)
        if strobe == ear.strobe:
            continue
        if after_byte and not strobe:       # the strobe goes back after a byte's third part
            ear.strobe, after_byte = 0, False
            continue
        ear.strobe = strobe
        busy = ear.kind is not None
        end = ear.listen(strobe, desk.flag(12) | desk.flag(13) << 1 | desk.flag(14) << 2)
        after_byte = busy and ear.kind is None
        if end == "receipt":
            z = payload(ear.values(), 2)
            if z is not None and z == expected:
                k = z[0] % 4
                state = state[k:] + state[:k]
                state[0] ^= z[0]
            expected = None
        elif end == "request":
            x = payload(ear.values(), 0)
            if x is None:
                bus.write(txf, 0)
                continue
            y = execute(state, x)
            expected = [(3 * y[-1] + x[0] + x[-1]) % 256]
            words = commands(x, y)
            bus.write_stream(txf, words[:4])        # the queue holds four
            for w in words[4:]:
                while not desk.interrupt():     # there is room for a word
                    desk.run(1)
                bus.write(txf, w)
