"""Dusky Aster, the device. The chip finds, times and decodes every run, and makes every
wire change of the answer. The processor gets decoded bytes and signs, and calculates.

Machine 0  decode   one table look-up in the store per run: mask -> two bits, or damage
Machine 1  delim    times mask 15 and says which of the three delimiters it was
Machine 2  pause    idle time, leader, first gap, receipt window; and it sends the answer
                    (it changes between five pages of program in the store)
Machine 3  edges    raises EDGE whenever the four wires change

What the processor receives (pads 12 to 15, the interrupt pin says "look now"):
  0..7   three bits of a decoded byte. Four of them carry the byte, its two bits of
         start step r, and two bits without meaning.
  8..15  a sign: DEAD, CLOSED, FRAME, or the kind of delimiter that has just ended.
What it sends: for each byte of the answer its four digits, the masks that belong to them
and the start step. The chip works out the length of every run from the digits itself.
Everything is at 48 MHz. A wire that is low reads as 1.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

RING = [1, 3, 2, 6, 4, 12, 8, 9, 5, 10, 14, 7]
STEP = [1, -2, 3, -4]

# flags: 0 and 1 "look now" from machines 0 and 1, 2 EDGE, 4 READY (a frame may come), 6 BROKEN
SOURCE = """
.define EDGE 2
.define READY 4
.define BROKEN 6

.program decode             ; ISR: the state. X: the digits so far. Y: the state BAD, always
public close:               ; the closing mask: 9 to 18 clocks after the check in w1
    set x, 25 [2]
lo: jmp pin late
    jmp x-- lo [4]
public w3:
    nop [14]
public w2:
    nop [14]
public w1:                  ; clock 9, 24, 39 or 198 of the run
    jmp pin late            ; too short
public run:
    wait 1 irq EDGE         ; clock 0 of a run. The watchdog leaves from here for late
    in pins, 4              ; ask the store: state and new mask
    mov isr, x
    in osr, 2               ; the digit of the run that has just ended is good: keep it
    mov x, isr
    pull                    ; the answer
    out isr, 6
    out pc, 5 [1]
public late:
    mov isr, y
.wrap_target
public hold:                ; a run whose length is nobody's business here
    jmp pin run
    jmp hold
public sig:                 ; a whole byte: to the processor
    mov osr, x
n:  out pins, 3
n1: irq set 0 [7]
    irq clear 0 [3]
    jmp !osre n
    jmp hold
public frame:               ; the gap after the leader: a frame begins
    out pins, 4
    jmp n1
public over:                ; dead or closed
    out pins, 4
    irq set 0 [7]
    irq clear 0
public dead:
    mov x, status
    jmp !x dead
    irq clear READY
    irq clear EDGE          ; and the state is 0 already
.wrap

.program edges
again:
    mov y, x
    irq set EDGE [1]
.wrap_target
    mov osr, pins           ; every third clock
    out x, 4
    jmp x!=y again
.wrap

.program delim              ; JMP PIN and input 26: all four wires are low
.wrap_target
public top:
    wait 1 gpio 26
    set y, 0
    set x, 31
e:  jmp pin f
    jmp done                ; low for 96 clocks or less
f:  jmp x-- e [1]
    mov osr, isr            ; two bits for every third clock from here
l:  out y, 2 [1]
    jmp pin l
done:
    mov x, status
    jmp !x ok
    set y, 0                ; the leader or the gap was wrong
ok: mov pins, ~y
    irq set 1 [3]           ; ready again 14 clocks after the delimiter
    irq clear 1
.wrap
"""

# The pages of machine 2. JMP PIN and input 30: all four wires are high.
PAGES = {
    "idle": """
.program idle               ; X times 16 loops of quiet, then a request may come
    mov isr, x
    in null, 4
    mov x, isr
a:  jmp pin a1
    jmp fresh
a1: mov y, status           ; has the processor sent an answer?
    jmp !y send
    jmp x-- a
    nop [IDLE_REST]
    jmp pin arm
fresh:
    wait 1 gpio 30
    set x, 16
    jmp 0
arm:
    irq clear BROKEN
    irq set READY
    wait 0 gpio 30
    set y, 1                ; the leader of a request
    set pins, LEADER
send:
    set pins, SEND
""",
    "leader": """
.program leader             ; about 100 clocks of the leader have gone
    jmp pin e               ; over already
    mov osr, pins
    out x, 4
    jmp x!=y bad
    set y, 5
    set x, LEAD_X [LEAD_D]
l:  jmp pin s
    jmp x-- l [2]
    jmp pin s               ; 3560 ns or less
r:  jmp pin ok
    jmp y-- r
bad:
    irq set BROKEN
    jmp z
ok: nop [23]                ; the gap: 28 to 33
    jmp pin g [7]
    jmp bad
g:  jmp pin gl
z:  wait 1 gpio 30          ; until the frame is over: change no page while machine 0 works
    set x, 14 [1]
b:  jmp pin c
    jmp z
c:  jmp x-- b [4]
    set x, 13
    set pins, IDLE
s:  set x, 13               ; three ways to come here late, when it is quiet already
    jmp k
e:  set x, 0
    jmp k
gl: set x, 8
k:  irq set BROKEN
    jmp b
""",
    "send": """
.program send
    set x, 2
    mov pindirs, x [31]     ; the leader of the answer
    nop [31]
    set y, 0 [SEND_D]
    set pins, BODY
""",
    "body": """
.program body               ; one byte of the answer. Y: 4 + (ring + place) % 3
    jmp y-- more
    mov pindirs, null [27]  ; the gap, only after the leader
more:
    pull
    out y, 3
    out pindirs, 4 [2]      ; the first mask, or the closing mask
    jmp y-- go
    set pins, AFTER
nx: out pindirs, 4
    mov pc, isr
l0: set y, 4
go: mov isr, y [7]
    out x, 2                ; a digit
    in x, 2
    jmp !osre nx
    mov pindirs, ~null      ; the delimiter lasts as long as this page takes to load
    set pins, BODY
    jmp l2                  ; 16: Y * 4 + digit
    jmp l2
    jmp l1
    jmp l0
    jmp l0
    jmp l0
    jmp l2
    jmp l1
    jmp l1
    jmp l1
    jmp l0
    jmp l2
l2: set y, 6 [29]
    jmp go
l1: set y, 5 [14]
    jmp go
""",
    "after": """
.program after              ; the closing mask is on
    nop [31]
    nop [31]
    nop [31]
    nop [AFTER_D]
    mov pindirs, null [AFTER_E]
    set x, 23
    mov isr, x
    set y, 2
    in y, 3
    mov x, isr              ; 186
    irq clear BROKEN
    jmp pin c
    irq set BROKEN          ; the receipt came too early
c:  irq set READY
w:  jmp pin w1
fell:
    set y, 4                ; the leader of a receipt
    set pins, LEADER
w1: jmp x-- w [1]
    jmp pin none
    jmp fell
none:
    irq set EDGE            ; no receipt: machine 0 stops waiting for it
    set x, AFTER_X [6]
    set pins, IDLE
""",
}
NUMBERS = dict(IDLE=0, LEADER=1, SEND=2, BODY=3, AFTER=4,
               IDLE_REST=16, LEAD_X=14, LEAD_D=0, SEND_D=10, AFTER_D=2, AFTER_E=31, AFTER_X=5)
POWER_UP = 19               # clocks

DEAD, CLOSED9, CLOSED5, FRAME = 8, 9, 10, 11        # signs of machine 0
AT_9, AT_8, AT_7, WRONG = 12, 13, 14, 15            # signs of machine 1


def place(i, u):            # the state "run i of a record, ring position u"
    return 1 + u if i == 0 else 5 + 12 * (i - 1) + u


IDLE, LEAD, START, AGAIN, BAD, CLOSE5, CLOSE9 = 0, 53, 54, 55, 31, 57, 58
MOVED = 56                  # place() gives 31 to a real state, which moves here


def state(i, u):
    s = place(i, u)
    return MOVED if s == BAD else s


def table(at):
    """1024 words: state * 16 + new mask -> next state, what to do, two bits or a sign."""
    words = [0] * 1024

    def rule(s, mask, after, do, bits=0):
        words[s << 4 | mask] = after | at[do] << 6 | bits << 11
    for s in range(64):     # what is not named below
        for mask in range(16):
            rule(s, mask, IDLE, "over", DEAD)
    for mask in range(1, 15):
        rule(BAD, mask, BAD, "hold")
        for s in (START, AGAIN):
            rule(s, mask, BAD, "hold")
            if mask in RING[:4]:
                u = RING.index(mask)
                rule(s, mask, state(0, u), "w1", u)
            if mask in (5, 9):
                rule(s, mask, CLOSE5 if mask == 5 else CLOSE9, "close")
        rule(CLOSE5, mask, BAD, "hold")
        rule(CLOSE9, mask, BAD, "hold")
    for s in (BAD, AGAIN, CLOSE5, CLOSE9):
        rule(s, 15, AGAIN, "hold")
    rule(IDLE, 1, LEAD, "hold")
    rule(IDLE, 4, LEAD, "hold")
    rule(LEAD, 0, START, "frame", FRAME)
    rule(CLOSE5, 0, IDLE, "over", CLOSED5)
    rule(CLOSE9, 0, IDLE, "over", CLOSED9)
    for i in range(5):
        for u in range(4 if i == 0 else 12):
            s = state(i, u)
            for mask in range(1, 15):
                rule(s, mask, BAD, "hold")
            rule(s, 15, START if i == 4 else AGAIN, "sig" if i == 4 else "hold")
            if i < 4:
                for v, step in enumerate(STEP):
                    to = (u + step) % 12
                    rule(s, RING[to], state(i + 1, to), "w%d" % (1 + (to + i) % 3), v)
    return words


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble(SOURCE)
    defines = ".define EDGE 2\n.define READY 4\n.define BROKEN 6\n" + "".join(
        ".define %s %d\n" % item for item in NUMBERS.items())
    pages = {name: assemble(defines + text)[name] for name, text in PAGES.items()}
    at = p["decode"].public
    host.store_write(0, table(at))
    host.store_banks(host=1, pages=1)
    for name, page in pages.items():
        host.store_page(NUMBERS[name.upper()], page)
    for sm, name in ((0, "decode"), (1, "delim"), (3, "edges")):
        host.load_program(p[name], sm)
    host.load_program(pages["idle"], 2)
    bus.write(R.PAD_IN_INV, 0xF)
    host.pin_match({0: 1, 1: 1, 2: 1, 3: 1})
    host.pin_match({0: 0, 1: 0, 2: 0, 3: 0}, second=True)

    decode = SMConfig.for_program(p["decode"]).set_in_pins(0).set_out_pins(12, 4).set_jmp_pin(16 + 2)
    decode.set_in_shift(False, True, 4).set_out_shift(True, False, 11)
    decode.set_mov_status(False, 0).set_status_irq(4).set_watchdog_ticks(at["late"], 9)
    delim = SMConfig.for_program(p["delim"]).set_out_pins(12, 4).set_jmp_pin(26)
    delim.set_out_shift(True, False, 32).set_mov_status(False, 0).set_status_irq(6)
    pause = SMConfig().set_in_pins(0).set_out_pins(0, 4).set_set_pins(27, 5).set_jmp_pin(30)
    pause.set_in_shift(False, False, 32).set_out_shift(True, False, 31).set_fifo_join("tx")
    pause.set_mov_status(False, 1)
    pause.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    edges = SMConfig.for_program(p["edges"]).set_in_pins(0).set_out_shift(True, False, 32)

    host.sm_init(0, decode)
    host.sm_exec(0, isa.encode_set(isa.SET_Y, BAD))
    host.sm_exec(0, isa.encode_jmp(0, at["dead"]))
    host.sm_init(1, delim)
    kinds = [1, 1, 1, 0, 0, 2, 2, 2, 0, 3, 3, 3, 3]     # delimiters of 7, 8, 9 units
    host.put(1, sum(k << 2 * i for i, k in enumerate(kinds)))
    host.sm_exec(1, isa.encode_pull())
    host.sm_exec(1, isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_OSR))
    host.sm_exec(1, isa.encode_jmp(0, 0))
    host.sm_init(2, pause)
    host.sm_exec(2, isa.encode_set(isa.SET_X, 16) | POWER_UP << 8)
    host.sm_init(3, edges, 2)
    host.look_up(0)
    bus.write(R.INTE, 1 << 8 | 1 << 9)
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB)
    host.enable_in_sync(15)


def with_check(x, d):
    c = 47 + d
    for a in x:
        c = ((c + a) * 13 ^ (a >> 2) ^ (c << 2)) & 255
    half = len(x) // 2
    return x[:half] + [c] + x[half:]


def payload(records, d):
    """The payload of a frame, or None. A record is (byte, start step), or None if damaged."""
    if not 2 <= len(records) <= 33 or None in records:
        return None
    before = 0
    for j, (b, r) in enumerate(records):
        if r != (before // 4 + d - j) % 4:
            return None
        before = b
    coded = [b for b, _ in records]
    half = (len(coded) - 1) // 2
    x = coded[:half] + coded[half + 1:]
    return x if with_check(x, d) == coded else None


def answer_words(x, y):
    """One word per byte: start, first mask, then four times a digit and its mask."""
    words, before = [], 0
    for j, b in enumerate(with_check(y, 1)):
        u = (before // 4 + 1 - j) % 4
        h = x[-1] + j * j
        word, at = 5 + (u + 2) % 3 | (1 + (RING[u] - 1 + h) % 14) << 3, 7
        for i in range(4):
            v = b >> 2 * i & 3
            u = (u + STEP[v]) % 12
            word |= (v | (1 + (RING[u] - 1 + h) % 14) << 2) << at
            at += 6
        words.append(word)
        before = b
    return words + [10 << 3]                            # start 0: the closing mask


def respond(s, x):
    y = []
    for a in x:
        i = s[0] & 3
        s[i] = (s[i] + a * 7 + 1) & 255
        y.append(a ^ s[(i + 1) % 4])
        s[0] = (s[0] + 1 + (a >> 4)) & 255
    return y


def serve(desk):
    bus, txf = desk.host.bus, R.sm_reg(2, R.SM_TXF)
    s, expected = [20, 1, 0, 3], None
    records, bits, open_, broken, waited = [], [], False, True, False
    while True:
        desk.run(1)
        look = desk.interrupt()
        if look == waited:
            continue
        waited = look
        if not look:
            continue
        sign = sum(desk.flag(12 + i) << i for i in range(4))
        if sign < 8:
            bits.append(sign)
        elif sign == FRAME:
            records, bits, open_, broken = [], [], True, False
        elif sign >= AT_9:
            word = sum(b << 3 * i for i, b in enumerate(bits))
            record = None
            if len(bits) == 4:                          # the digits came last one first
                record = sum((word >> 6 - 2 * i & 3) << 2 * i for i in range(4)), word >> 8 & 3
            bits = []
            if not open_ or broken:
                pass
            elif sign == AT_7:
                records.append(record)
            elif sign == AT_8 and records and expected is None:
                records.insert(len(records) - 1, record)
            elif sign == AT_9 and records and expected is None:
                records[-1] = record
            else:
                broken = True
        else:                                           # dead or closed
            good, open_, bits = open_ and not broken, False, []
            if expected is not None:                    # this was the time of the receipt
                z = payload(records, 2) if good and sign == CLOSED9 else None
                if z == expected:
                    k = z[0] % 4
                    s = s[k:] + s[:k]
                    s[0] ^= z[0]
                expected = None
                continue
            x = payload(records, 0) if good and sign == CLOSED5 else None
            if x is None:
                continue
            y = respond(s, x)
            expected = [(5 * y[0] - x[-1] + len(x)) % 256]
            for i, word in enumerate(answer_words(x, y)):
                while i >= 7 and not bus.poll() & 0x40:
                    pass
                bus.write_stream(txf, [word])
            waited = desk.interrupt()
