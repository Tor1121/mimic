"""Osprey, the device. The chip hears and sends the frames, the processor works on bytes.

Machine 0  edges   sees every change of the four wires within 2 clocks and names the mask that ended
Machine 1  timer   puts the length of that mask beside it
Machine 2  prefix  turns the masks of a byte into its bits (0, 10, 110, 111)
Machine 3  judge   follows the frame with two look-ups for each mask: is the time legal, and may this
                   mask stand here? It tells the processor codes and bytes on the pads 12 to 15, four
                   bits at a time, and pulses its interrupt pin.
           sender  the other page of machine 3: leader, gap, runs, delimiters and close of the answer

What the processor hears (three times four bits: a code, then a byte):
  0 to 3    a byte ended properly. The byte, and in the code what its last two bits must be XORed with
  7, 8, 9   a delimiter: append, replace the last one, replace the last two
  14        that last byte was damaged after all        (a damaged byte says nothing before its delimiter)
  10, 11    a request, a receipt has begun              12, 13    it has ended, and properly
It never hears a level, a time or a mask. Nothing after code 10 or 11 means: the frame died.
Flags: 0 the interrupt pin, 4 "the next mask, please" (3 to 2), 5 our own answer is on the wires.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

SOURCE = """
.program edges                  ; machine 0. X the wires now, Y the mask of this run. 10 clocks for a change
public chg:
    wait 0 irq 5                ; our own answer is not listened to: held here until it is over
    jmp y-- a                   ; the mask less one
a:  in y, 4
    mov y, pins
    jmp !y let
    in status, 1                ; to another mask
    jmp fin
let:
    in null, 1 [1]              ; released
fin:
    push
.wrap_target
public top:
    mov x, pins
    jmp x!=y chg
.wrap

.program timer                  ; machine 1. Y is always 127. 10 clocks from an event to the next look
.wrap_target
public start:
quick:
    jmp !osre evone
    jmp x-- quick               ; 128 looks of 2 clocks
    jmp !osre evtwo
    mov x, y
    jmp !osre evtwo
    jmp slow
late:
    jmp !osre evlate            ; every other clock, also here
    set x, 0
slow:
    jmp !osre evtwo             ; then 128 steps of 8 clocks
    nop
    jmp !osre evtwo
    nop
    jmp !osre evtwo
    nop
    jmp !osre evtwo
    jmp x-- slow
    jmp !osre evlate            ; and then it stays at the last step
    jmp late
evlate:
    in null, 7
    in y, 1
    jmp send [2]
evtwo:
    in x, 7
    in y, 1
    jmp send [2]
evone:
    in x, 7
    in null, 1 [3]
send:
    in osr, 5                   ; the mask on top
    push
    mov x, y
    out null, 32
.wrap

.program prefix                 ; machine 2. Y the bits of this byte so far
.wrap_target
    pull peek                   ; the mask less one, then its time
    mov isr, y
    out x, 1
    jmp !x token
    out x, 1                    ; 12 13 14: none, one or two bits still to come from the length
    jmp !x done
    out null, 1
    jmp low
token:
    out null, 1
    out x, 1
    jmp !x low
    in x, 1                     ; 110 or 111
    in x, 1
    out x, 1
    in x, 1
    jmp done
low:                            ; 0 or 10
    out x, 1
    jmp !x nil
    in x, 1
nil:
    in null, 1
done:
    mov y, isr
    pull
    out x, 13                   ; mask and time
    in x, 13
    wait 1 irq 4
    push
.wrap

.program judge                  ; machine 3. X the state
.wrap_target
    pull
    out isr, 9
    push                        ; how long was it?
    in x, 6
    in osr, 4
    push                        ; what follows this mask in this state?
    out x, 12
    pull
    out y, 4                    ; the class of the time
look:
    pull
    out pc, 5
sign:                           ; tell the processor: a code, then eight bits
    out isr, 4
    in x, 12
    set y, 2
s1: mov pins, isr
    irq set 0
    in null, 4
    irq clear 0
    jmp y-- s1
    jmp go
miss:
    out null, 6
    jmp go
chain:
    out isr, 6
    in y, 4
    push
    jmp look
answer:
    set pins, 1                 ; the page that sends
public tok:
    out x, 4
    jmp x!=y miss
go: out x, 6
public first:
    irq set 4                   ; the next run, please
.wrap

.program sender                 ; machine 3, page 1. A unit is 14 clocks and every run gets 3 more
    irq set 5                   ; machine 0 looks away
    set x, 2
    mov pindirs, x              ; leader, 173 clocks
    set x, 9 [11]
s2: jmp x-- s2 [15]
    mov pindirs, null           ; gap, 31 clocks
record:                         ; 30 clocks from here to the first run
    pull
    out y, 3                    ; its runs less one
    out pc, 5                   ; odd, even or final
public odd:                     ; the level tells the processor that a record went out
    irq set 0
    jmp ready
public even:
    irq clear 0 [1]
ready:
    nop [24]
run:
    out pindirs, 4
    out x, 4
s3: jmp x-- s3 [13]
    jmp y-- run
    mov pindirs, ~null [31]     ; delimiter, 101 clocks
    nop [31]
    jmp record [6]
public final:
    set x, 10 [26]
    mov pindirs, x              ; close, 203 clocks
    set x, 11 [9]
s4: jmp x-- s4 [15]
    mov pindirs, null [3]
    irq clear 0
    irq clear 5                 ; machine 0 reports the end of the answer
    set x, STATE_AFTER
    mov x, ~x                   ; the state "after our answer"
    set pins, 0                 ; back to the judge
"""

# ---- tables -------------------------------------------------------------
# class of a duration: 0 short or between two numbers of units, 1..9 units, 10 leader, 11 close and
# released, 12 none of them but long enough for a pause before a receipt, 13 longer than that
# pause may be, 14 idle, 15 only the processor's word that the answer is ready
T = 2 * 125 / 6                 # ns of one look
def classify(count, released):
    """count: looks (2 clocks each) between two changes, as machine 1 finds it. The bands hold for
    every unit from 300 to 309 ns."""
    def seen(lo, hi):           # what a legal duration can be counted as
        return int(lo / T + 1e-9) <= count <= -int(-(hi / T) // 1)
    for k in range(1, 10):
        if seen(300 * k, 309 * k + 55):
            return k
    if seen(3600, 3719): return 10
    if seen(4200, 4290) and released: return 11
    if count >= 527: return 14
    if count >= 299: return 13
    return 12 if count >= 19 else 0


# The store: words 0 to 511 give the class of a time, the other 512 are 32 rows of 16 words. A row is
# a state (the column is the mask less one) or a second question (the column is the class of the time).
# States: (bits left, 0 or 1 for the next group of masks), or 2 1 0 bits left, "delim" when the byte
# is complete, "badw" in a damaged byte, "dead" until the next idle time.
def tables(p, go_index):
    """A word is the place the judge jumps to, and what it finds there: tok | class wanted | next state,
    sign | code | next state, go | next state, chain | row. After a wrong class tok reads its fail
    state from the word's top bit and, as the word comes twice, its lowest five: that fixes two rows."""
    pc = dict(tok=p.symbols["tok"], sign=p.symbols["sign"], go=p.symbols["go"], chain=p.symbols["chain"],
              answer=p.symbols["answer"])
    dead, badw = (pc["tok"] << 1 & 63) - 32, (pc["tok"] << 1 & 63) - 31
    free = [r for r in range(32) if r not in (dead, badw)]
    row = {}
    def r(name):
        if name == "dead": return dead
        if name == "badw": return badw
        if name not in row: row[name] = free.pop(0)
        return row[name]
    mem = [0] * 1024
    def put(name, col, word):
        mem[512 + 16 * r(name) + col] = word
    S = lambda name: 32 + r(name)
    tok = lambda exp, nxt, fail: pc["tok"] | exp << 5 | S(nxt) << 9 | (fail == "badw") << 15
    sign = lambda code, nxt: pc["sign"] | code << 5 | S(nxt) << 9
    go = lambda nxt: pc["go"] | S(nxt) << 5
    chain = lambda name: pc["chain"] | S(name) << 5
    # by the class of the time
    def by_time(name, good, other):
        for k in range(16):
            put(name, k, good.get(k, go(other)))
    by_time("Z", {14: go("start"), 15: pc["answer"]}, "dead")
    by_time("Zgap", {2: go((8, 0)), 14: go("start")}, "dead")
    by_time("Zafter", {**{k: go("startr") for k in range(3, 13)}, 14: go("start")}, "dead")
    by_time("L", {10: sign(10, "gap")}, "dead")
    by_time("Lr", {10: sign(11, "gap")}, "dead")
    by_time("C", {11: sign(12, "dead")}, "badw")
    by_time("Cr", {11: sign(13, "dead")}, "badw")
    by_time("K0", {1: sign(0, "delim")}, "badw")
    by_time("K1", {2: sign(0, "delim"), 3: sign(1, "delim")}, "badw")
    by_time("K2", {k: sign(k - 3 ^ 2, "delim") for k in (3, 4, 5, 6)}, "badw")
    by_time("D", {k: sign(k, (8, 0)) for k in (7, 8, 9)}, "dead")
    # by the mask less one
    def by_mask(name, special, other, delim="D"):
        for v in range(16):
            put(name, v, chain("Z") if v == 15 else other)
        if delim: put(name, 14, chain(delim))
        for v, w in special.items(): put(name, v, w)
    by_mask("dead", {}, go("dead"), None)
    by_mask("badw", {}, go("badw"))
    by_mask("start", {0: chain("L")}, go("dead"), None)
    by_mask("startr", {3: chain("Lr")}, go("dead"), None)
    by_mask("gap", {15: chain("Zgap")}, go("dead"), None)
    by_mask("after1", {15: go("after")}, go("dead"), None)
    by_mask("after", {15: chain("Zafter")}, go("dead"), None)
    todo, seen = [(8, 0)], set()
    while todo:
        n, par = todo.pop(0)
        if (n, par) in seen: continue
        seen.add((n, par))
        special = {}
        for i in range(4):
            left = n - (1, 2, 3, 3)[i]
            nxt = (left, 1 - par) if left > 2 else left
            if left > 2: todo.append(nxt)
            special[i + 4 * par] = tok(1 + n % 3, nxt, "badw")
        if n == 8:
            special.update({4: chain("C"), 8: chain("Cr"), 14: go("dead")})
        by_mask((n, par), special, go("badw"))
    for n in range(3):
        by_mask(n, {11 + n: chain("K%d" % n)}, go("badw"))
    by_mask("delim", {}, sign(14, "badw"))
    assert len(row) + 2 <= 32, len(row)
    # the class of a time: bit 8 not released, bit 7 the slow part, 6..0 what is left of 127
    for i in range(512):
        left = i & 127
        count = 135 + 4 * (127 - left) if i & 128 else 5 + 127 - left
        mem[i] = classify(count, i < 256)
        if i & 128 and left == 0: mem[i] = 14
    mem[go_index] = 15
    return mem, {k: 32 + v for k, v in row.items()} | {"dead": 32 + dead}
GO = 128        # the slow part at its very end and released: only the processor asks for it

class Inbox:
    """Codes and bytes from the chip -> a frame. feed(nibble) returns (direction, payload) at the end of one."""
    def __init__(self): self.reset(None)
    def reset(self, d):
        self.d, self.records, self.byte, self.part, self.bad = d, [], None, None, d is None
    def feed(self, v):
        if self.part is not None:                       # the two halves of a byte follow every code
            self.part.append(v)
            if len(self.part) < 3: return None
            code, hi, lo = self.part
            self.part = None
            return self.code(code, hi << 4 | lo)
        self.part = [v]
    def code(self, code, b):
        if code < 4: self.byte = b ^ code
        elif code in (10, 11): self.reset(0 if code == 10 else 2)
        elif code == 14: self.byte = None
        elif 7 <= code <= 9:
            back = code - 7
            if self.d and back or back > len(self.records): self.bad = True
            else:
                if back: del self.records[-back:]
                self.records.append(self.byte)
            self.byte = None
        elif code in (12, 13):
            d, good = self.d, not self.bad and self.d == (0 if code == 12 else 2)
            coded, self.bad, self.d = self.records, True, None
            return (d, unpack(coded, d) if good else None)
def check(x, d):
    c = 5 + 41 * d
    for a in x: c = ((c * 9) ^ (a * 7) ^ (c >> 3)) & 255
    return c
def unpack(coded, d):
    if not 2 <= len(coded) <= 33 or None in coded: return None
    out, p = [], 0
    for j, t in enumerate(coded):
        p = t ^ ((p // 64 + j + d) & 3) * 85
        out.append(p)
    n = len(out) - 1
    x = [0] * n
    x[1::2], x[::2] = out[:n // 2], out[n // 2 + 1:]
    return x if check(x, d) == out[n // 2] and (d == 0 or n == 1) else None


# ---- the answer ---------------------------------------------------------
# The processor works out the bytes and the sheet's list W for each byte: pairs of numbers from 1 to 14
# and from 1 to 6. One pair is one byte in the queue. What a pair is on the wires, how long a unit
# lasts and all the rest of the frame is the sender's business.
def coded(x, d):
    c = check(x, d)
    return x[1::2] + [c] + x[::2]
def word(b, p, j, d):
    t = format(b ^ ((p // 64 + j + d) & 3) * 85, "08b")
    w = []
    while len(t) >= 3:
        i = 0 if t[0] == "0" else 1 if t[1] == "0" else 2 + int(t[2])
        w.append((1 + i + 4 * (len(w) % 2), 1 + len(t) % 3))
        t = t[(1, 2, 3, 3)[i]:]
    return w + [(12 + len(t), int("1" + t, 2) - len(t) // 2)]
def request(x, s):
    y, s = [], list(s)
    for a in x:
        i = (a + s[-1]) % 4
        v = s[i]
        s[i] = (v ^ a) + (v & a) // 2
        y.append((s[i] + a) & 255)
    return y, s
def records(x, y, where):
    """The answer as queue words, one list for each byte."""
    out, p = [], 0
    for j, b in enumerate(coded(y, 1)):
        h = (x[-1] ^ x[j % len(x)]) + len(x)
        runs = [1 + (m - 1 + h) % 14 | k - 1 << 4 for m, k in word(b, p, j, 1)]
        p = b
        data = bytes([len(runs) - 1 | where["even" if j % 2 else "odd"] << 3] + runs)
        data += bytes(-len(data) % 4)
        out.append([int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data), 4)])
    return out + [[where["final"] << 3]]

where = {}
def setup(desk):
    host, bus = desk.host, desk.host.bus
    shape = assemble(".define STATE_AFTER 0\n" + SOURCE)
    mem, state = tables(shape["judge"], GO)
    p = assemble(".define STATE_AFTER %d\n" % (63 - state["after1"]) + SOURCE)
    where.update(p["sender"].public)
    host.store_write(0, mem)
    host.store_banks(host=1, pages=1)
    host.store_page(0, p["judge"])
    host.store_page(1, p["sender"])
    for sm, name in enumerate(("edges", "timer", "prefix", "judge")):
        host.load_program(p[name], sm)
    bus.write(R.PIO_COMPAT, 1 << R.PIO_COMPAT_PAD_INPUTS_LSB)   # the machines see the wires and no flags
    bus.write(R.PAD_IN_INV, 0xF)                                # 1 is a wire pulled low
    edges = SMConfig.for_program(p["edges"]).set_in_pins(0).set_in_shift(False, False, 32).set_mov_status(False, 15)
    timer = SMConfig.for_program(p["timer"]).set_in_shift(True, False, 32).set_out_shift(True, True, 32).set_tx_link()
    prefix = SMConfig.for_program(p["prefix"]).set_in_shift(False, False, 32).set_out_shift(False, False, 32).set_tx_link().set_tx_peek()
    judge = SMConfig.for_program(p["judge"]).set_in_shift(False, False, 32).set_out_shift(True, True, 32).set_tx_link()
    judge.set_out_pins(0, 16).set_set_pins(27, 5)
    judge.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(0, edges, p["edges"].public["top"])
    host.sm_init(1, timer)
    host.sm_init(2, prefix)
    host.sm_init(3, judge)
    for sm, register, value in ((1, isa.MOVD_Y, 127), (1, isa.MOVD_X, 152), (3, isa.MOVD_X, state["dead"])):
        host.put(sm, value)
        host.sm_exec(sm, isa.encode_pull())
        host.sm_exec(sm, isa.encode_mov(register, 0, isa.SRC_OSR))
        host.sm_exec(sm, isa.encode_out(isa.OUT_NULL, 32))
    host.sm_exec(1, isa.encode_jmp(0, p["timer"].public["start"]))
    host.sm_exec(3, isa.encode_jmp(0, p["judge"].public["first"]))
    host.look_up(3)
    bus.write(R.INTE, 1 << 8)                                   # flag 0 is the interrupt pin
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB)
    host.enable_in_sync(15)

def nibble(desk):
    return sum(desk.flag(12 + i) << i for i in range(4))

def send(desk, words):
    """GO, then the records. The interrupt pin changes when the chip begins a record."""
    bus, queue = desk.host.bus, R.sm_reg(3, R.SM_TXF)
    batch, todo, waiting = [GO | 15 << 9], list(words), [len(r) for r in words[:-1]]
    inside = rest = 0           # words in the queue, and those of the record on the wires among them
    level = False
    while todo or waiting:
        while todo and inside + len(todo[0]) <= 4:
            batch += todo[0]
            inside += len(todo.pop(0))
        if batch:
            bus.write_stream(queue, batch)
            batch = []
        if desk.interrupt() != level:
            level = not level
            inside -= rest + 1
            rest = waiting.pop(0) - 1
        else:
            desk.run(1)

def serve(desk):
    state, inbox, wanted, high = [2, 5, 9, 11], Inbox(), None, False
    while True:
        desk.run(1)
        now = desk.interrupt()
        rising, high = now and not high, now
        if not rising:
            continue
        frame = inbox.feed(nibble(desk))
        if frame is None:
            continue
        d, x = frame
        if d == 0:
            wanted = None
            if x is not None:
                y, state = request(x, state)
                wanted = [(y[0] ^ (x[0] + x[-1]) & 255) % 256]
                send(desk, records(x, y, where))
                high = desk.interrupt()
        elif x is not None and x == wanted:
            k = x[0] % 4
            state = state[k:] + state[:k]
            state[0] ^= x[0]
            wanted = None
