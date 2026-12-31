"""Program 53, Tawny Owl: the chip is the device.

The chip measures every run, decides every width, turns words of four runs into bytes,
finds leader, gap, delimiters, close and idle, and makes every edge of the answer. The
processor gets one token for each record (byte, tag r, "damaged", "which delimiter") and
the signs "request began / ended properly". It edits the list, checks r and the checksum,
keeps the state and hands back the runs of the answer as numbers (mask, units).

Machine 0  classes  follows the mask, shows its class on inputs 24 and 25; idle clock
Machine 1  words    one table look-up for each run: expected width, two bits of the byte
Machine 2  symbols  collects the bits of a byte for machine 3; sends the answer
Machine 3  frames   leader, gap, delimiters, close (five pages of the store)

All counts are clocks of 48 MHz. Inside the chip 1 means "wire is low" (PAD_IN_INV).
Flags: 0 two bits are on the line / time to answer, 1 mask 5 seen, 2 mask 9 seen,
3 mask 15 or idle has begun, 4 idle for 22 us, 5 the gap is nearly over, 6 our answer has ended, 7 word complete.
Inputs: 24 class P0 (4 7 8 11), 25 class P1 (1 2 13 14), 26 mask 15, 28 bit line, 30 idle.
In a word the class changes with every run, so one input shows the end of a run.

A width of k units is accepted when it fits any legal U (300 to 309), with one clock for the
sampling: 13-20, 27-34, 42-49, 56-63 and 71-78 clocks for 1 to 5 units. Leader, gap and
delimiters have windows of ten clocks. REPORT.md has the measured limits.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

WORDS = """
.program words              ; machine 1. JMP PIN is input 26
public p0:                  ; a run of class P0 must end in the next eight clocks
    wait 1 gpio 24
    wait 0 gpio 24
    jmp join
public p1:
    wait 1 gpio 25
    wait 0 gpio 25 [1]
.wrap
public poll:                ; until the end of a delimiter or of the gap
    jmp pin w15
    mov x, status
    jmp !x poll
    wait 0 gpio 30
    jmp join [1]
public full:                ; four good runs, then mask 15
    irq set 7
    jmp done
public s5:                  ; one unit each. The store chose the entry, p0 or p1 follows
    nop [14]
public s4:
    nop [13]
public s3:
    nop [14]
public s2:
    nop [12]
    out pc, 3
done:
    irq set 0
w15:
    jmp pin w15
    jmp join [1]
.wrap_target
join:                       ; ISR holds the state: ask the table about this run
    in pins, 4
    pull
    irq set 0
    out null, 1             ; two bits of the byte, through the second CRC unit
    out null, 1
    out isr, 6
    out pc, 4
public late:                ; no end in time: damaged, or the longer width of a first run
    mov isr, null [5]
    out x, 1                ; the store says which. This is state 1 or 0
    in x, 6
    jmp !x poll
    jmp join
"""

SYMBOLS = """
.program symbols            ; machine 2. JMP PIN is flag 7
.wrap_target
    wait 1 irq 0
    in pins, 1              ; NRZI: 1 if the line stayed
    in pins, 1
    jmp pin whole
    mov x, status           ; is there an answer?
    jmp x-- 0
    pull
    out y, 8                ; records less one
    set pindirs, 2 [31]     ; leader, 177 clocks: U = 307
    set x, 8
a:  jmp x-- a [15]
    set pindirs, 0 [28]     ; 30
record:
    pull
run:
    out pindirs, 4          ; 15 clocks a unit
    out x, 4 [11]
u:  jmp !x n
    jmp x-- u [13]
n:  jmp !osre run
    set pindirs, 15 [5]     ; delimiter, 105, the last one 104
    set x, 5
b:  jmp x-- b [15]
    jmp y-- record
    set pindirs, 10 [10]    ; close, 204
    set x, 11
c:  jmp x-- c [15]
    set pindirs, 0
    irq set 6
    irq clear 0             ; what the other machines made of the answer
    jmp again
whole:
    push noblock
again:
    irq clear 7
    in pins, 1
.wrap
"""

FRAMES = """
.program start              ; machine 3: idle, then the first edge of a frame
                            ; every wait gives up after 10 clocks and goes on at the vector
again:
    set y, again
    wait 1 gpio 30
    set y, other
    wait 1 irq 6            ; is this the idle after our own answer?
    nop [26]
    set x, 23
    mov isr, x
    in null, 1
    mov x, isr              ; 46
    wait 1 gpio 30          ; idle for 800 ns?
    set y, t1
w1: wait 0 gpio 30
    set y, 4                ; at most 12400 ns: this can be a receipt
    jmp check [1]
t1: jmp x-- w1
other:
    set y, f
f:  pull noblock            ; throw away words nobody asked for
w2: wait 0 gpio 30
    mov x, status           ; 22 us?
    jmp !x again
    set y, 1                ; a request
check:
    mov isr, null
    in pins, 4
    mov x, isr
    mov isr, null
    jmp x!=y again          ; the wrong leader
    nop [31]
    jmp x-- c1 [25]
c1: jmp !x c2
    set pins, RECEIPT
vector:                     ; the same address in all pages
    mov pc, y
c2: set pins, REQUEST

.program body
    set y, 0
    wait 0 gpio 30          ; the leader is still there
    wait 1 gpio 30          ; and ends in time
    nop [21]
    irq set 5 [1]           ; machine 1 may wait for the end of the gap
    wait 1 gpio 30
    wait 0 gpio 30
    mov pins, ~x            ; tell the processor: a request (15), a receipt (12)
.wrap_target
    irq clear 5
    irq clear SEEN
    irq clear 3
    mov y, ~null [5]        ; one less every 11 clocks
b:  wait 1 irq 3
    jmp pin delimiter
over:                       ; idle, or something wrong
    set pins, CLOSE
delimiter:
    set x, 0 [9]
    set y, 9
d:  jmp y-- d [7]
    pull noblock            ; the word, or 0
    set x, 2
o:  set y, 0
    jmp pin in15            ; before the window: still low, or it was too short
    jmp over
longer:                     ; the next window begins 15 clocks after the last one
    jmp x-- o
    jmp over
    nop
    nop
in15:
    wait 0 gpio 26
    in osr, 12
    in x, 4                 ; 2, 1, 0 for 7, 8, 9 units
.wrap
vector:
    jmp y-- b               ; Y is 0 in all other waits
    jmp longer

.program close
    set x, 18               ; was that 4200 to 4290 ns after the last delimiter?
    mov x, ~x
    jmp x!=y no
    set y, no
    wait 1 irq SEEN         ; and the right mask?
    set x, SEEN
    mov pins, x             ; ended properly: 1 request, 2 receipt
    set pins, START
no: mov pins, null          ; over, and not good
    set pins, START
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
vector:
    mov pc, y
"""

P0, P1 = (4, 7, 8, 11), (1, 2, 13, 14)


def classes():
    """Machine 0: the machine is at the address that equals the mask, one clock per look."""
    lines = [".program classes", ".side_set 3"]
    for m in range(16):
        side = 1 if m in P0 else 5 if m in P1 else 0
        what = {0: "jmp idle", 5: "irq set 1", 9: "irq set 2", 15: "irq set 3"}.get(m, "mov pc, pins")
        lines.append("    %s side %d" % (what, side))
    return "\n".join(lines) + """
    mov pc, pins side 0
idle:
    irq clear 4 side 0 [3]
    set x, 1 side 0 [3]     ; a delimiter may have ended just now: machine 3 must be ready
    irq set 3 side 0
w:  wait 0 gpio 30 side 0
    mov pc, pins side 0
public quiet:
    jmp x-- half side 0
    irq set 4 side 0        ; 22 us
    irq clear 5 side 0      ; left over if a gap was too long
    jmp w side 0
half:
    irq set 0 side 0        ; 11 us: the time to answer
    jmp w side 0
"""


VECTOR = 30                                     # the same address in all pages of machine 3
PAGES = dict(START=0, REQUEST=1, RECEIPT=2, CLOSE1=3, CLOSE2=4)
IDLE_TICKS = 520
TOKEN, ROOM = 1 << 3, 1 << 6                  # interrupt pin: machine 3 has a word, machine 2 has room


def runs_of(b, r):
    """BYTE TO RUNS of the sheet."""
    u, w = 1 if r % 2 else 4, []
    for i in range(4):
        v = (b >> (2 * i)) % 4
        u ^= (1 << (v % 2)) | (4 << (v // 2))
        w.append((u, 1 + ((v + i + r) % 5)))
    return w


def table(at):
    """What machine 1 finds at state << 4 | mask.
    State 0: a word begins. 1: the first run was longer than its short width.
    Then 16 states (r, B, D) after each of the first three runs and 4 (r) after the fourth."""
    def entry(bits, state, where, then, longer=0):
        tail = longer << 3 if where < 5 else then << 1 | longer
        return bits << 14 | state << 8 | where << 4 | tail
    entries = [entry(0, 0, at["poll"], 0)] * 1024

    def after(i, r, m):
        return 50 + r if i == 3 else 2 + 16 * i + 4 * r + (m >> 1 & 1) + 2 * (m >> 3 & 1)
    first = {}
    for r in range(4):
        entries[50 + r << 4 | 15] = entry(r, 0, at["full"], 0)
        for b in range(256):
            w = runs_of(b, r)
            for i, (m, k) in enumerate(w):
                v = b >> 2 * i & 3
                if i == 0:
                    first.setdefault(m, {})[k] = (v, r)
                    continue
                p = at["p0"] if m in P0 else at["p1"]
                entries[after(i - 1, r, w[i - 1][0]) << 4 | m] = entry(
                    v, after(i, r, m), p if k == 1 else at["s%d" % k], p)
    for m, widths in first.items():
        (short, (v, r)), (long, (_, q)) = sorted(widths.items())
        p = at["p0"] if m in P0 else at["p1"]
        entries[m] = entry(v, after(0, r, m), p if short == 1 else at["s%d" % short], p, 1)
        # the bit that says "longer" went over the line as well, so turn the next one round
        entries[16 | m] = entry(v ^ 2, after(0, q, m), p if long - short == 2 else at["s2"], p)
    return entries


def setup(desk):
    host, bus = desk.host, desk.host.bus
    words = assemble(WORDS)["words"]
    symbols = assemble(SYMBOLS)["symbols"]
    ring = assemble(classes())["classes"]

    def pages(seen):
        names = dict(SEEN=seen, START=PAGES["START"], REQUEST=PAGES["REQUEST"], RECEIPT=PAGES["RECEIPT"], CLOSE=PAGES["CLOSE%d" % seen])
        return assemble("".join(".define %s %d\n" % n for n in names.items()) + FRAMES)
    host.store_write(0, table(words.public))
    host.store_banks(host=1, pages=1)
    request, receipt = pages(1), pages(2)
    for name, program in (("START", request["start"]), ("REQUEST", request["body"]), ("RECEIPT", receipt["body"]),
                          ("CLOSE1", request["close"]), ("CLOSE2", receipt["close"])):
        host.store_page(PAGES[name], program)
    host.load_program(ring, 0)
    host.load_program(words, 1)
    host.load_program(symbols, 2)
    host.load_program(request["start"], 3)

    bus.write(R.PAD_IN_INV, 0xF)
    host.pin_match({0: 1, 1: 1, 2: 1, 3: 1})
    host.pin_match({0: 0, 1: 0, 2: 0, 3: 0}, second=True)
    # one-bit "CRCs": the register is the parity of what was shifted. Set A shows (1, 0) on the
    # two status inputs while it is 0, set B (0, 1), and a unit that is off (0, 0).
    host.crc_config(0, 1, 1, residue=0)
    host.crc_config(1, 1, 1, residue=1, send_inverted=True)
    host.crc_route(1 << 1)
    host.coder_config(nrzi=True, stuff=0, idle=1)

    m0 = SMConfig.for_program(ring).set_in_pins(0).set_sideset_pins(24).set_crc()
    m0.set_watchdog_ticks(ring.public["quiet"], IDLE_TICKS)
    m1 = SMConfig.for_program(words).set_in_pins(0).set_jmp_pin(26).set_set_pins(24, 3).set_crc()
    m1.set_in_shift(False, True, 10).set_out_shift(False, False, 32)
    m1.set_mov_status(False, 0).set_status_irq(5).set_watchdog_ticks(words.public["late"], 8)
    m2 = SMConfig.for_program(symbols).set_in_pins(28).set_jmp_pin(23).set_coder()
    m2.set_in_shift(False, False, 32).set_out_shift(True, False, 32).set_mov_status(False, 1)
    m2.set_out_pins(0, 4).set_set_pins(0, 4)
    m3 = SMConfig.for_program(request["body"]).set_in_pins(0).set_jmp_pin(26).set_set_pins(27, 5)
    m3.set_out_pins(12, 4).set_in_shift(False, True, 16).set_out_shift(True, False, 32).set_tx_link()
    m3.set_mov_status(False, 0).set_status_irq(4).set_watchdog_ticks(VECTOR, 10).set_host_width(16)
    m3.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(0, m0)
    host.sm_init(1, m1, words.public["late"])
    host.sm_exec(1, isa.encode_set(isa.SET_PINS, 1))        # its CRC unit runs from now on
    host.sm_init(2, m2)
    host.sm_init(3, m3)
    host.sm_set_pindirs(3, 1 << 4, 1 << 4)                  # pad 4 is the fifth bit of machine 0's jump: keep it low
    host.look_up(1)
    bus.write(R.INTE, TOKEN)
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


# ---- the processor: bytes only -------------------------------------------------------------

def checksum(x, d):
    c = 61 + 57 * d
    for a in x:
        c = (((c >> 2) | (c << 6)) ^ (a * 27) ^ (c // 2)) & 255
    return c


class Records:
    """The list of records of one frame, edited as the sheet says."""

    def __init__(self):
        self.list, self.good = [], True

    def token(self, t):
        how, word = t & 15, t >> 4
        drop = 2 - how                              # delimiter 7, 8, 9
        if drop > len(self.list):
            self.good = False
            return
        if drop:
            del self.list[-drop:]
        if word & 3 != 3:                           # the chip saw no whole word here
            self.list.append(None)
            return
        bits = ~word >> 2 & 0x3FF                   # pairs of bits, the first pair on top, then r
        byte = 0
        for i in range(4):
            byte |= (bits >> (8 - 2 * i) & 3) << 2 * i
        self.list.append((byte, bits & 3))

    def payload(self, d):
        if not self.good or not 2 <= len(self.list) <= 33 or None in self.list:
            return None
        p = 0
        for j, (b, r) in enumerate(self.list):
            if r != (j + p + d * 3) % 4:
                return None
            p = b
        coded = [b for b, _ in self.list]
        x = coded[-2::-1]
        return x if checksum(x, d) == coded[-1] else None


def answer(y, x):
    """The records of the answer as numbers: mask and units less one, a nibble each."""
    out, p = [], 0
    coded = y[::-1] + [checksum(y, 1)]
    for j, b in enumerate(coded):
        h = sum(x[j % len(x):]) ^ j
        word = 0
        for i, (m, k) in enumerate(runs_of(b, (j + p + 3) % 4)):
            word |= (1 + (m - 1 + h) % 14 | k - 1 << 4) << 8 * i
        out.append(word)
        p = b
    return [len(coded) - 1] + out


def serve(desk):
    host = desk.host
    state, wanted, records, send, sign = [6, 12, 3], None, None, [], 0
    while True:
        now = sum(desk.flag(12 + i) << i for i in range(4))
        if send:                                    # the interrupt pin now means: room in the queue of machine 2
            if desk.interrupt():
                host.put(2, send.pop(0))
                if not send:
                    host.bus.write(R.INTE, TOKEN)
            else:
                desk.run(4)
        elif desk.interrupt():
            t = host.get(3)
            if records is not None:
                records.token(t)
        elif now != sign:
            sign = now
            if sign in (15, 12):                    # a request or a receipt has begun
                records, kind = Records(), 0 if sign == 15 else 2
                if kind == 0:
                    wanted = None
            elif records is not None:
                x = records.payload(kind) if sign == {0: 1, 2: 2}[kind] else None
                records = None
                if kind == 0 and x is not None:
                    y = []
                    for a in x:
                        i = (a + state[0]) % 3
                        u = state[i]
                        y.append((u + 3 * a + state[1]) & 255)
                        state[i] = ((u >> 1) | ((a & 1) << 7)) ^ a
                    send, wanted = answer(y, x), [(7 * y[0] + x[-1] + len(y)) % 256]
                    host.bus.write_stream(R.sm_reg(2, R.SM_TXF), send[:4])
                    send = send[4:]
                    if send:
                        host.bus.write(R.INTE, ROOM)
                elif kind == 2:
                    if x is not None and x == wanted:
                        k = x[0] % 3
                        state = state[k:] + state[:k]
                        state[0] ^= x[0]
                    wanted = None
        else:
            desk.run(4)
