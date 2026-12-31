"""Pine Comet, device side, for the Mimic chip.

The chip finds the frames, measures every run, turns runs into bytes and makes every
wire change of the answer. The processor gets whole bytes and signs, edits the list of
records, calculates checks and answers, and keeps the state s. REPORT.md has the story.

Machine 0  watch    knows at every clock which mask is on the wires. It shows the others which kind
                    of mask it is and tells them when mask 15 or idle has come
Machine 1  widths   times the two runs of a record and the closing mask (page RUNS).
                    For an answer it sends the leader and hands the records to machine 2 (page FEED)
Machine 2  codes    follows the masks and lets the store turn a record into a byte (page READ).
                    Sends the records of the answer and begins the closing mask (page SEND)
Machine 3  frames   times pauses and the end of the answer (page PAUSE), and leaders, gaps and
                    delimiters. It has the words for the processor (page FRAME)

Wires A to D are pads 0 to 3, inverted at the input: 1 is a wire that is pulled low.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

# Flags
NAMES = dict(
    MORE=0,     # machine 2 to 1: the next record of the answer, please
    GO=1,       # machine 1 to 2: the first record of the answer starts in 102 clocks
    BEGIN=3,    # to machine 2: a record begins, or (with a word in its queue) an answer must be sent
    ANSWER=4,   # up from the start of an answer until its closing mask
    EVENT=5,    # machine 0 to 3: mask 15 or idle
    SYNC=6,     # machine 0 to 2: the same, 14 clocks later
    ARMED=7,    # machine 3 to 0: this may be the leader of a frame
    # Inputs
    MID=24,     # from machine 0: the mask is 7 to 14 (or 15 or idle came less than 14 clocks ago)
    LATE=25,    # from machine 0: in the gap after the leader, or mask 15 for 80 clocks and more
    FULL=26,    # comparator: mask 15
    IDLE=30,    # comparator: mask 0
    # Pages
    RUNS=0, FEED=1, READ=2, SEND=3, PAUSE=4, FRAME=5)

SOURCE = """
.program watch              ; machine 0. X never changes: where machine 1 goes for a start
.side_set 1                 ; MID. The first 16 words are one for each mask
    jmp event       side 1
    mov pc, pins    side 0  ; masks 1 to 6: stay on the word of the mask
    mov pc, pins    side 0
    mov pc, pins    side 0
    mov pc, pins    side 0
    mov pc, pins    side 0
    mov pc, pins    side 0
    mov pc, pins    side 1  ; masks 7 to 14
    mov pc, pins    side 1
    mov pc, pins    side 1
    mov pc, pins    side 1
    mov pc, pins    side 1
    mov pc, pins    side 1
    mov pc, pins    side 1
    mov pc, pins    side 1
event:                      ; mask 15, or idle by the jump above
    irq set EVENT   side 1 [13]
    irq set SYNC    side 0 [15]
    set y, 2        side 0
d:  jmp y-- d       side 0 [15]
    jmp pin full    side 0
    nop             side 0 [15]
    in y, 32        side 0  ; idle, or mask 15 for less than 80 clocks: this frame is over
public start:               ; the timeout leads here too
    wait 1 irq ARMED side 0
    wait 1 gpio IDLE side 0 ; the end of the leader
    set pins, 4     side 1
    wait 0 gpio IDLE side 1 ; the end of the gap
public go:
    set pins, 0     side 0
    irq set BEGIN   side 0
    in x, 32        side 0
    mov pc, pins    side 0
full:
    set pins, 4     side 1 [6] ; LATE
    wait 0 gpio FULL side 1 ; wraps to go

.program runs               ; machine 1, page RUNS. X: 5 less (k-1), 6 or 7. Y the same
main:
    pull
    mov pc, osr [4]         ; to first or over
public first:               ; the first window opens 12 clocks after the mask changed
    set x, 5
run_1:                      ; a window of 7 clocks for each k: 12 to 18, 27 to 33, 42, 57, 72 and 86 to 92
    jmp pin early
    wait 1 gpio MID         ; the timeout leaves for late
    set y, 5 [23]
run_2:
    jmp pin late_2 [6]
    jmp bad
late_2:
    jmp pin next_2
    jmp send
next_2:
    jmp y-- step_2
    jmp bad
step_2:
    jmp !y run_2 [4]
    jmp run_2
public late:
    jmp x-- step_1
    set y, 12               ; longer than 6 U: only a closing mask can be right, 200 to 208 clocks
cl: jmp pin bad
    jmp y-- cl [6]
    jmp pin bad [8]
    jmp pin send            ; X = 7, Y = 15
bad:
    set y, 11               ; the store has no word for this that a wrong record could find too late
send:
    in x, 3
    in y, 4
    push
    jmp main
step_1:
    jmp !x run_1 [4]
    jmp run_1
early:                      ; MID was up already: a wrong width, or mask 9 that closes a receipt
    set x, 6
    set y, 11 [14]
    jmp pin run_2 [22]      ; the last window is 201 to 207 clocks, with X = 6 and Y = 0
    jmp bad
public over:
    set pins, FEED

.program feed               ; machine 1, page FEED
    set y, 28               ; an answer that comes later than this would start too late
ask:
    mov x, status
    jmp !x begin
    jmp y-- ask [7]
    jmp back                ; no answer
begin:
    pull                    ; two records in a word
    irq set ANSWER
    out isr, 16
    push
    irq set BEGIN
    set x, 2 [7]
    mov pindirs, x [31]     ; the leader: 173 clocks
    nop [31]
    jmp hold [31]
public late:                ; the same address as in RUNS
    jmp hw
hold:
    nop [4]
    irq set GO [31]
    nop [31]
    nop [7]
    mov pindirs, null
more:
    pull ifempty
    out isr, 16
    mov x, isr
hw: wait 1 irq MORE
    push
    jmp !x back             ; that was the end mark
    jmp more
back:
    irq set EVENT           ; if machine 3 still waits for the end of a frame, this frees it
    set pins, RUNS

.program read               ; machine 2, page READ
.side_set 1                 ; its CRC unit is on. It only makes the bits visible to machine 3: a 0 while it is off
again:
    wait 1 irq BEGIN side 0
    mov x, status   side 1
    jmp !x answer   side 1
    mov osr, pins   side 1
    out x, 4        side 1
    jmp look        side 1
all:                        ; mask 15 or idle: ISR has the masks since the last one
    mov osr, isr    side 1
    out null, 7     side 1
    out x, 25       side 1
    jmp !x ok       side 1
    mov isr, ~null  side 1  ; more than two, or the first above 7
ok: wait 1 irq SYNC side 0 [15]
    nop             side 0 [15]
    pull            side 0  ; the widths. For a wrong one they may be late: that does no harm
    out y, 4        side 0 [4]
    in osr, 3       side 0
    push            side 0 [5]
    pull            side 0  ; the store: which Y belongs to it, then the byte
    out x, 4        side 0
    jmp x!=y again  side 0  ; machine 3 sees zeros: damaged
    nop             side 1
bits:
    out null, 1     side 1
    jmp !osre bits  side 1
    jmp again       side 1
answer:
    set pins, SEND  side 1
change:
    in y, 4         side 1
look:
    jmp !x all      side 1
    jmp pin all     side 1
    mov y, x        side 1
public same:
    mov osr, pins   side 1
    out x, 4        side 1
    jmp x!=y change side 1

.program send               ; machine 2, page SEND. A run of k takes 14k+3 clocks, U is 300 ns
.side_set 1
    wait 1 irq GO   side 0
record:                     ; mask 15 (or the gap) goes on for 102 clocks
    pull            side 0 [15]
    in osr, 10      side 0 [7]
    push            side 0 [15]
    out null, 10    side 0 [11]
    out y, 6        side 0 [14]
    pull            side 0
    jmp !y close    side 0 [15]
    in y, 6         side 0
    in osr, 4       side 0
    push            side 0
    out null, 4     side 0
    in y, 6         side 0
    in osr, 4       side 0
    push            side 0
    out null, 4     side 0
    out x, 3        side 0 [1]
    out y, 3        side 0 [4]
    pull            side 0
    out pindirs, 4  side 0
a:  jmp x-- a       side 0 [13]
    pull            side 0
    irq set MORE    side 0
    out pindirs, 4  side 0
b:  jmp y-- b       side 0 [13]
    nop             side 0 [1]
    mov pindirs, ~null side 0
    jmp record      side 0
close:
    set x, 10       side 0 [15]
    mov pindirs, x  side 0
    irq clear ANSWER side 0
    set pins, READ  side 0

.program pause              ; machine 3, page PAUSE. X: the leader mask that would be right now, 0 for none
    set x, 0 [31]
    set y, 6 [31]
public count:
    wait 0 gpio IDLE        ; the timeout leaves for tick: 112 clocks in all
    jmp !x early
    mov y, x
    mov osr, pins
    out null, 4
    out x, 4
    jmp x!=y early
    irq set ARMED
    mov isr, ~y [31]
    set pins, FRAME
public tick:
    jmp y-- count
    jmp !x arm
    set x, 0                ; too late for a receipt
    set y, 3 [3]
    jmp count
arm:
    set x, 1                ; it was idle for 22 us
    jmp count
public restart:
    set y, 8
    wait 1 gpio IDLE [31]
    jmp count [4]
early:
    mov x, status
    jmp !x restart
ours:                       ; this is our own answer: wait for its closing mask and end it
    mov x, status
    jmp x-- ours
    set x, 11 [6]
h:  jmp x-- h [15]
    mov pindirs, null [31]
    set y, 4 [5]
    mov osr, pins [2]
    out x, 3                ; 4 if all wires are still high: from here a receipt may come. Wraps to count

.program frame              ; machine 3, page FRAME. ISR has the kind of the leader
    set x, 4 [31]
    jmp pin quit [1]        ; the leader was too short
lead:                       ; 172 to 180 clocks, X keeps the class
    jmp pin gap
    jmp x-- lead
    jmp quit
delimiter:
    mov osr, ~x
    out y, 3
c:  jmp y-- c               ; the longer the leader, the later
    set y, 31 [8]
window:                     ; 8 clocks for each k from 7 on, 15 clocks apart
    jmp pin width [7]
    set y, 1                ; a wrong width
    jmp value
public tick:                ; the same address as in PAUSE: a timeout only repeats the wait and costs no clock
    wait 1 irq EVENT [31]
    set y, 8 [31]
bits:
    in pins, 1
    jmp y-- bits
    jmp pin delimiter
    in y, 7                 ; idle: the end of the frame
    push [7]
quit:
    set pins, PAUSE
long:
    jmp y-- window [5]
    jmp quit                ; mask 15 does not end
width:
    jmp pin long
value:
    in y, 7
    jmp tell
gap:
    irq clear EVENT [23]    ; of a frame that was not followed
    jmp pin gap_a [7]
    jmp quit
gap_a:
    jmp pin quit
tell:
    push
    jmp tick
"""
PAGES = "runs feed read send pause frame".split()

# ------------------------------------------------------------------ the code of the sheet


def rotations(v):
    return [(v >> i | v << 8 - i) & 255 for i in range(8)]


RANK = {u: h for h, u in enumerate(sorted({min(rotations(v)) for v in range(256)}))}


def runs(v):
    """The two runs (mask, k) of a byte, after it was inverted for its place."""
    t = rotations(v)
    u = min(t)
    h, i = RANK[u], t.index(u)
    return (1 + h % 6, 1 + h // 6), (7 + i, 1 + u.bit_count() % 6)


# ------------------------------------------------------------------ the store
# Machine 2 asks with ten bits. For a record: 3 bits of the first mask, 4 of the second, X of
# machine 1. The word has the Y that belongs to it in its low 4 bits, then a 1 and the byte, high
# bit first. Each bit is stored as the difference to the one before (machine 3 sees their sum).
# An answer uses the questions that no request can ask: one for each byte, then two for its masks.
CLOSED_REQUEST, CLOSED_RECEIPT = 5, 9       # with a 0 before the byte
CODE = {3: 12, 4: 13, 5: 14, 1: 0, 2: 1, 6: 2}                  # masks in the words for the answer
CODE.update(zip(range(7, 15), (3, 4, 5, 6, 7, 8, 9, 10)))
TURN = ([2, 3] + [5, 6, 7] + [a << 3 | 2 for a in range(1, 7)] + [58, 59, 60])      # for the 14 rotations of masks


def place(v):
    """Where the store has the runs of a byte: its bits with two zeros between them."""
    return (v & 0xE0) << 2 | v & 0x1F


def table():
    damaged = 1 << 4                        # shows machine 3 a 0 and eight more
    unused = damaged | 14                   # machine 1 never says 14
    words = [unused] * 1024

    def entry(y, ok, v):
        word, last = y, 1
        for i, bit in enumerate([ok] + [v >> n & 1 for n in range(7, -1, -1)]):
            word |= (bit ^ last) << 4 + i
            last = bit
        return word

    def fill(at, word):
        assert words[at] == unused
        words[at] = word

    for v in range(256):
        (m1, k1), (m2, k2) = runs(v)
        fill(m1 << 7 | m2 << 3 | 6 - k1, entry(6 - k2, 1, v))
        fill(place(v), CODE[m1] | CODE[m2] << 4 | k1 - 1 << 8 | k2 - 1 << 11)
    fill(5 << 3 | 7, entry(15, 0, CLOSED_REQUEST))
    fill(9 << 3 | 6, entry(0, 0, CLOSED_RECEIPT))
    for turn, high in enumerate(TURN):
        for m, code in CODE.items():
            fill(high << 4 | code, 1 + (m - 1 + turn) % 14 | damaged)
    return words


# ------------------------------------------------------------------ setup


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    at = {name: p[name].public for name in p}
    assert at["runs"]["over"] == 31 and at["runs"]["late"] == at["feed"]["late"] and at["pause"]["tick"] == at["frame"]["tick"]
    assert at["read"]["same"] == 29 and at["pause"]["count"] == 2

    host.store_write(0, table())
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    for sm, name in enumerate(("watch", "runs", "read", "pause")):
        host.load_program(p[name], sm)

    bus.write(R.PAD_IN_INV, 0xF)
    host.pin_match({0: 1, 1: 1, 2: 1, 3: 1})
    host.pin_match({0: 0, 1: 0, 2: 0, 3: 0}, second=True)
    # The CRC units are only used as wires between machines: the first for MID and LATE, the
    # second for the bits that machine 2 shows to machine 3.
    host.crc_config(0, 1, 1, residue=0)
    host.crc_config(1, 1, 1, residue=1, send_inverted=True)
    host.crc_route(1 << 2)

    pages = 1 << R.EXTCTRL_PAGES_LSB
    watch = SMConfig.for_program(p["watch"]).set_in_pins(0).set_jmp_pin(NAMES["FULL"]).set_crc()
    watch.set_in_shift(False, True, 32).set_sideset_pins(24).set_set_pins(24, 3).set_wrap(at["watch"]["go"], 31)
    watch.set_watchdog_ticks(at["watch"]["start"], 900)
    width = SMConfig().set_jmp_pin(NAMES["MID"]).set_set_pins(27, 5).set_out_pins(0, 4)
    width.set_in_shift(False, False, 32).set_out_shift(True, False, 32).set_tx_link().set_mov_status(False, 1)
    width.set_watchdog_ticks(at["runs"]["late"], 7)
    codes = SMConfig.for_program(p["read"]).set_in_pins(0).set_jmp_pin(NAMES["FULL"]).set_crc()
    codes.set_sideset_pins(24).set_set_pins(27, 5).set_out_pins(0, 4).set_wrap(at["read"]["same"], 31)
    codes.set_in_shift(False, False, 32).set_out_shift(True, False, 13).set_tx_link().set_mov_status(False, 1)
    frames = SMConfig().set_in_pins(28).set_jmp_pin(NAMES["LATE"]).set_set_pins(27, 5).set_out_pins(0, 4)
    frames.set_in_shift(False, False, 32).set_out_shift(True, False, 32).set_status_irq(NAMES["ANSWER"])
    frames.set_wrap(at["pause"]["count"], 31).set_watchdog_ticks(at["pause"]["tick"], 111).set_host_width(16)
    for c in (width, codes, frames):
        c.extctrl |= pages
    host.sm_init(0, watch, at["watch"]["start"])
    host.sm_init(1, width)
    host.sm_init(2, codes)
    host.sm_init(3, frames, at["pause"]["restart"])
    host.sm_exec(0, isa.encode_set(isa.SET_X, at["runs"]["first"]))
    host.look_up(2)
    bus.write(R.INTE, 1 << 3)                       # the interrupt pin: a word from machine 3
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


# ------------------------------------------------------------------ the processor


def check(x, d):
    c = 221 - 43 * d
    for j, a in enumerate(x):
        c = ((c * 17 + a * 11 + j) ^ (c >> 3) ^ (a << 2)) & 255
    return c


def pack(x, d):
    return x[::2] + [check(x, d)] + x[1::2]


def inverted(data, d, sent=None):
    """The bytes of a frame, inverted where the sheet says so. `sent` for the way out."""
    result, p = [], 0
    for j, b in enumerate(data):
        w = b ^ (p // 16 + j + d) % 4 * 85
        result.append(w)
        p = b if sent else w
    return result


def payload(records, d):
    """The payload of a frame that ended properly, or None. Records are (byte or None, k)."""
    kept = []
    for v, k in records:
        if k == 7:
            kept.append(v)
        elif d or not kept or k not in (8, 9):
            return None
        elif k == 8:
            kept.insert(len(kept) - 1, v)
        else:
            kept[-1] = v
    if not 2 <= len(kept) <= 33 or None in kept or d == 2 and len(kept) != 2:
        return None
    data = inverted(kept, d)
    n = len(data) - 1
    half = (n + 1) // 2
    x = [0] * n
    x[::2], x[1::2] = data[:half], data[half + 1:]
    return x if check(x, d) == data[half] else None


def execute(s, x):
    y = []
    for a in x:
        i = (s[0] + a) % 4
        y.append((s[i] ^ a ^ s[-1]) & 255)
        s = [(s[i] + a) & 255] + s[:i] + s[i + 1:]
    return s, y


def answer(x, y):
    """Two records in a word: each the place of its byte and the turn of its masks. 0 ends the answer."""
    n = len(x)
    half = [place(v) | TURN[(x[j * j % n] ^ j + n) % 14] << 10
            for j, v in enumerate(inverted(pack(y, 1), 1, sent=True))] + [0]
    half += [0] * (len(half) % 2)
    return [a | b << 16 for a, b in zip(half[::2], half[1::2])]


REQUEST, RECEIPT = 0xFFFE, 0xFFFB           # words of machine 3: a leader and its gap were right


def serve(desk):
    host = desk.host
    txf = R.sm_reg(1, R.SM_TXF)
    s, z = [21, 34, 55, 89], None           # z: the receipt that would be right
    kind, records = None, []
    while True:
        if not desk.interrupt():
            desk.run(1)
            continue
        word = host.get(3)
        if word in (REQUEST, RECEIPT):
            kind, records = word, []
            continue
        code, v, good = word & 127, word >> 7 & 255, word >> 15
        if code != 127:                     # a record. 31, 30, 29 are k = 7, 8, 9
            records.append((v if good else None, 38 - code))
            continue
        x = None                            # the end. Machine 1 waits a while for an answer
        if kind == REQUEST and not good and v == CLOSED_REQUEST:
            x = payload(records, 0)
        if x:
            s, y = execute(s, x)
            z = (x[0] + 9 * y[-1] + y[0]) % 256
            words = answer(x, y)
            host.bus.write_stream(txf, words[:2])
            for w in words[2:]:
                while not host.bus.poll() & 1 << 5:
                    pass
                host.put(1, w)
        else:
            if kind == RECEIPT and not good and v == CLOSED_RECEIPT and z is not None \
                    and payload(records, 2) == [z]:
                k = z % len(s)
                s = s[k:] + s[:k]
                s[0] ^= z
            z = None
        kind, records = None, []
