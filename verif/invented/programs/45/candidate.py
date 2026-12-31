"""Elm Lantern, sheet 45. The chip is the device.

Machine 0  frame    leader, gap and every delimiter: measures them, says 7, 8, 9 or "dead"
Machine 1  classes  turns the four wires into two signals, times the idle; pages: encode, receipt
Machine 2  runs     measures the five runs of a record against a table, and the closing mask; page: send
Machine 3  symbols  one symbol a run, one word a record or pause, for the processor

The processor gets, for each record, five symbols and the chip's verdicts. It edits the list,
undoes the byte code, checks, calculates and gives back the bytes of the answer, each with the
number its masks are turned by. The chip makes masks and widths of them and times every change.

"Clocks" are 20.83 ns. A duration of N clocks means: the first sample after the change is N
samples after the first sample of the run. All windows below were chosen so that every legal
duration passes and every duration 100 ns outside fails, at any phase (REPORT.md).
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

FRAME, CLASSES, RUNS, SYMBOLS = range(4)

# Flags of the chip. A processor's word shows them all, as the chip's decisions:
#   ARMED   22 us of idle came before this leader      TXON   a frame has ended with a good closing mask
#   RWIN    this leader began 0.8 to 12.4 us after     GOOD   the record had five legal runs
#           our answer                                 K8,K9  the delimiter was longer than 7, than 8
#   LIVE    leader, gap and all delimiters were legal  CLOSE  (inside the chip) our closing mask has begun
DEFINES = dict(ARMED=0, RWIN=1, LIVE=2, TXON=3, GOOD=4, K8=5, K9=6, CLOSE=7,
               D_TABLE=0, D_ENCODE=1, D_RECEIPT=2, D_RUNS=3, D_SEND=4)

# Input pins inside the chip: 24 is "all four low, or none", 25 is 24 or "mask 5 to 8" (both made by
# machine 1 with the CRC unit's status pins), 26 is "all four low", 30 is "none low".
SOURCE = """
.program frame              ; machine 0, JMP PIN is 24. OSR holds what a window that has passed is worth
.wrap_target
public top:                 ; no frame, or a dead one. Address 0: an empty OSR executed is "jmp 0"
    irq clear LIVE
    wait 0 irq TXON         ; not our own answer
    wait 1 gpio 30
    wait 0 gpio 30          ; the leader begins. This is clock 0
    set x, 4 [9]
l1: jmp x-- l1 [31]
    jmp pin top             ; 170 clocks or less
    set x, 4
l2: jmp pin l3              ; to 172, 174, 176, 178, 180
    jmp x-- l2
    jmp top
l3: mov osr, ~x             ; Y = 3 to 7: the leader's length, and so U
    out y, 3
    mov osr, null [GAP]
    jmp pin gap
    jmp top
gap:
    set x, 1 [2]
    jmp w
n1: jmp x-- c [1]
    set x, 1                ; the window: 4 and 7 clocks after its first look
w:  jmp pin w1
    irq set LIVE            ; the gap or the delimiter was legal
    wait 1 gpio 24          ; all four low: a delimiter begins
    pull peek               ; "irq set K8" and "irq set K9"
    mov x, y
dl: jmp x-- dl
    set x, 29 [1]
    jmp c
w1: jmp x-- w [1]
    out exec, 16            ; the window has passed: K8, K9, dead
    set x, 0 [2]            ; the next one is 15 clocks later
c:  jmp pin n1              ; every 3 clocks: still low?
.wrap

.program classes            ; machine 1, IN 0, JMP PIN is 30
.side_set 3
; the address is the mask. side 0: nothing, 1: pin 25, 5: pins 24 and 25
    jmp x-- 17   side 5     ; 0: idle. Every other clock, 17 times in all, then to "long"
.wrap
    mov pc, pins side 0
    mov pc, pins side 0
    mov pc, pins side 0
    mov pc, pins side 0
    mov pc, pins side 1
    mov pc, pins side 1
    mov pc, pins side 1
    mov pc, pins side 1
    mov pc, pins side 0
    mov pc, pins side 0
    mov pc, pins side 0
    mov pc, pins side 0
    mov pc, pins side 0
    mov pc, pins side 0
    mov pc, pins side 5
leave:
    set x, 17    side 5
    mov pc, pins side 5     ; 17
.wrap_target
public long:
    set x, 28    side 5 [3]
    mov isr, x   side 5 [3]
    in null, 2   side 5
    mov x, isr   side 5     ; 112
l:  jmp pin a    side 5 [1]
    jmp leave    side 5
a:  mov y, status side 5 [1]    ; bytes for an answer?
    jmp !y go    side 5 [1]
    jmp x-- l    side 5 [2]
    irq set ARMED side 5    ; 22 us without an edge
    jmp long     side 5
go: mov isr, null side 5
    set pins, D_ENCODE side 0

.program encode             ; machine 1: a byte becomes five masks and a width. No timing here
.side_set 3
; the word, low bits first: 4 times (number, two data bits) for runs 3 to 0, "last", number for run 4
rec:
    pull peek    side 0     ; 0, then 18
.wrap
g2: jmp !osre f  side 0
    in null, 8   side 0
    out x, 1     side 0
    in x, 1      side 0     ; 0 in the last record
    in y, 3      side 0     ; the width less 1
    mov y, x     side 0
    out x, 4     side 0
    jmp x-- i    side 0
i:  in x, 4      side 0
    jmp y-- rec  side 0
    set pins, D_RECEIPT side 0
d:  jmp y-- a    side 0     ; count down modulo 14
    set y, 13    side 0
    jmp a        side 0
h:  jmp y-- g    side 0     ; modulo 6
    set y, 5     side 0
    jmp g        side 0
.wrap_target
run:
    out y, 4     side 0     ; 18
    out x, 2     side 0
a:  jmp x-- d    side 0
    mov x, ~y    side 0     ; the mask is 14 - Y
    jmp x-- e    side 0
e:  in x, 4      side 0
    jmp !osre run side 0
    pull block   side 0     ; again, for the sum of the data bits
    mov osr, ~osr side 0
    set y, 0     side 0
f:  out null, 4  side 0
    out x, 2     side 0
g:  jmp x-- h    side 0
    jmp g2       side 0

.program receipt            ; machine 1: ends our closing mask, then times the receipt's start
.side_set 3
    wait 1 irq CLOSE side 0     ; 0, then 18
.wrap
yes:
    irq set RWIN side 0
no: set x, 18    side 0
    set pins, D_TABLE side 0
p3: set y, P3_Y  side 5 [3]
o3: set x, P3_X   side 5
m3: jmp pin b3   side 5
    jmp no       side 0
b3: jmp x-- m3   side 5 [2]
    jmp y-- o3   side 5
    irq set ARMED side 5
z:  jmp pin z    side 5
    jmp no       side 0
b2: jmp x-- m2   side 5 [2]
    jmp y-- o2   side 5
    jmp p3       side 5
    nop          side 0
    nop          side 0
.wrap_target
    set x, 31    side 0     ; 18
e1: jmp x-- e1   side 0 [3]
    set x, 16    side 0 [C2]
e2: jmp x-- e2   side 0 [3]
    mov pindirs, null side 0    ; the end of our answer
    irq clear TXON side 5
    set x, E_X   side 5 [E_D]
e3: jmp x-- e3   side 5 [3]
    jmp pin p2   side 5
    jmp no       side 0     ; too early
p2: set y, P2_Y  side 5
o2: set x, P2_X   side 5
m2: jmp pin b2   side 5
    jmp yes      side 0

.program runs               ; machine 2, JMP PIN is 24. A wait of 8 clocks goes to "bad"
public bad:                 ; a bad record: wait for its delimiter, or for the idle
    wait 1 gpio 24
    irq clear GOOD
.wrap_target
h1: jmp pin h1              ; a record begins
    in null, 5
ev: in pins, 4 [5]          ; state and mask: the table knows the rest
    out x, 7
    out y, 5
    out pc, 4
public lo:                  ; a run without pin 25
    jmp x-- lo
    wait 0 gpio 25          ; too early?
public lo1:
    wait 1 gpio 25          ; too late?
    jmp ev1
public good:
    irq set GOOD
.wrap
public cl:
    jmp c1
public hi:                  ; a run with pin 25
    jmp x-- hi
    wait 1 gpio 25
    wait 0 gpio 25
ev1:
    in y, 5
    jmp ev
c1: jmp pin bad             ; mask 5 or 9 at the start of a record: the closing mask?
    jmp x-- c1
    set x, 3
c2: jmp pin ce              ; 199 to 207 clocks
    jmp x-- c2
    jmp bad
ce: wait 1 gpio 30
    irq set TXON
    set x, 29               ; how long the processor may take: 464 turns of the loop in "send"
    mov isr, x
    in null, 4
    mov x, isr
    set pins, D_SEND

.program send               ; machine 2: our answer. The unit is 15 clocks, the leader 177: U = 307 ns
    mov isr, null [T_D]
t:  jmp !osre go            ; the first masks are here
    jmp x-- t
    irq clear TXON          ; no answer. Not before 21.95 us, and so no leader before that either
end:
    set pins, D_RUNS
go: set x, 2
    mov pindirs, x
    set x, 10 [10]
a:  jmp x-- a [14]
    mov pindirs, null [28]
    jmp rec
    nop
m:  jmp l [13]
rec:
    out pindirs, 4 [14]
    out pindirs, 4 [29]
    out pindirs, 4 [31]
    nop [12]
    out pindirs, 4 [31]
    nop [27]
    out pindirs, 4          ; run 4: 15 clocks for each unit of its width
    out x, 3 [12]
l:  jmp x-- m
    mov pindirs, ~null [31] ; the delimiter, 104 clocks, 105 before the closing mask
    nop [31]
    nop [31]
    out x, 1
    out null, 8
    jmp x-- rec [5]
    set x, 10
    mov pindirs, x
    irq set CLOSE           ; machine 1 ends it. This one has to be ready for the receipt
    jmp end

.program symbols            ; machine 3, IN 0, JMP PIN is 26
n0: mov y, x                ; a new run with mask X
    jmp x-- n1
n1: in x, 4                 ; its symbol: 0 to 13
.wrap_target
    mov osr, pins
    out x, 4
    jmp x!=y chg
.wrap
chg:
    mov osr, ~isr
    jmp pin e15
    jmp !x e0
    jmp n0
e0: out y, 4                ; a pause. One run since the last one or since the delimiter?
    jmp cm [3]
e15:
    irq clear K8
    irq clear K9
    out y, 20               ; a delimiter. Five runs?
cm: out x, 28
    jmp !x ok
    mov y, ~null
ok: wait 0 gpio 26          ; the delimiter is over
    mov osr, pins
    out null, 16
    mov isr, y
    in osr, 9               ; the flags, and pin 24: 1 for a pause
    push block
    irq clear ARMED
    irq clear RWIN
public start:
    mov isr, ~null
    wait 0 irq TXON
idle:
    mov osr, pins
    out x, 4
    jmp !x idle
    jmp n0
"""
TUNE = dict(GAP=22, T_D=11, P3_X=21, P3_Y=4, P2_X=22, P2_Y=5, C2=2, E_X=8, E_D=1)

# A run of width k may end after this many clocks, and has to within the next seven
LOOK = {1: 12, 2: 26, 3: 41, 4: 55, 5: 70, 6: 85}


def table(at):
    """512 words: 32 states times 16 masks. A word is X, the next state, the address."""
    FIRST, ONE, TWO, THREE, FOUR, END, DEAD = 0, 1, 5, 11, 17, 23, 24
    words = []
    for state in range(32):
        for mask in range(16):
            # a wrong mask: wait for its end, or 8 clocks, whichever comes first
            x, after, to = 0, DEAD, "hi" if mask in (0, 5, 6, 7, 8, 15) else "lo1"
            low, high = 1 <= mask <= 4, 5 <= mask <= 8
            t = (mask - 1) & 3
            if state == FIRST and low:
                x, after, to = LOOK[1] - 12, ONE + t, "lo"
            elif state == FIRST and mask in (5, 9):
                x, to = 93, "cl"
            elif ONE <= state < TWO and high:
                x, after, to = LOOK[2] - 14, TWO + (state - ONE + t) % 6, "hi"
            elif TWO <= state < THREE and low:
                x, after, to = LOOK[3] - 13, THREE + (state - TWO + t) % 6, "lo"
            elif THREE <= state < FOUR and high:
                x, after, to = LOOK[4] - 14, FOUR + (state - THREE + t) % 6, "hi"
            elif FOUR <= state < END and mask == 14:
                x, after, to = max(0, LOOK[1 + state - FOUR] - 13), END, "lo"
            elif state == END and mask == 15:
                x, after, to = 0, FIRST, "good"
            words.append(x | after << 7 | at[to] << 12)
    return words


def setup(desk):
    host, bus = desk.host, desk.host.bus
    names = {**DEFINES, **TUNE}
    p = assemble("".join(".define %s %d\n" % item for item in names.items()) + SOURCE)
    host.store_write(0, table(p["runs"].symbols))
    host.store_banks(host=1, pages=1)
    for page, name in ((0, "classes"), (1, "encode"), (2, "receipt"), (3, "runs"), (4, "send")):
        host.store_page(page, p[name])
    for sm, name in enumerate(("frame", "classes", "runs", "symbols")):
        host.load_program(p[name], sm)
    bus.write(R.PAD_IN_INV, 0xF)                        # 1 is a wire pulled low
    host.pin_match({0: 1, 1: 1, 2: 1, 3: 1})
    host.pin_match({0: 0, 1: 0, 2: 0, 3: 0}, second=True)
    # The CRC unit calculates nothing. It is never given a bit, so its register stays at 2**31.
    # Pin 25 is that bit, pin 24 says whether the residue of the selected set is the same.
    host.crc_config(0, 32, 1, residue=0, init=1 << 31)
    host.crc_config(1, 32, 1, residue=1 << 31, init=1 << 31)

    frame = SMConfig.for_program(p["frame"]).set_jmp_pin(24).set_out_shift(True, False, 32).set_tx_peek()
    classes = SMConfig.for_program(p["classes"]).set_in_pins(0).set_jmp_pin(30).set_sideset_pins(24).set_crc()
    classes.set_set_pins(27, 5).set_out_pins(0, 4).set_mov_status(False, 1).set_tx_peek()
    classes.set_in_shift(False, True, 16).set_out_shift(True, False, 24)
    runs = SMConfig.for_program(p["runs"]).set_in_pins(0).set_jmp_pin(24).set_out_pins(0, 4).set_set_pins(27, 5)
    runs.set_in_shift(False, True, 9).set_out_shift(True, True, 16).set_tx_link()
    runs.set_watchdog_ticks(p["runs"].symbols["bad"], 7)
    symbols = SMConfig.for_program(p["symbols"]).set_in_pins(0).set_jmp_pin(26).set_fifo_join("rx")
    symbols.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    for c in (classes, runs):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(FRAME, frame)
    host.sm_init(CLASSES, classes)
    host.sm_init(RUNS, runs, p["runs"].symbols["bad"])
    host.sm_init(SYMBOLS, symbols, p["symbols"].symbols["start"])
    for instruction in (isa.encode_set(isa.SET_X, 9), isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_X),
                        isa.encode_in(isa.SRC_X, 2), isa.encode_mov(isa.MOVD_X, 0, isa.SRC_ISR)):
        host.sm_exec(CLASSES, instruction)              # X = 37: it runs about 38 clocks before the wires have power
    host.look_up(RUNS)
    host.put(FRAME, isa.encode_irq(False, False, DEFINES["K8"]) | isa.encode_irq(False, False, DEFINES["K9"]) << 16)
    bus.write(R.INTE, 1 << SYMBOLS)                     # the interrupt pin: a word is waiting
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


# ---------------------------------------------------------------- the processor: bytes only

def check(x, d):
    c = 33 + 39 * d
    for a in x:
        c = (((c & 15) << 4 | c >> 4) + a * 11 + (c ^ a) // 4) & 255
    return c


def turn(coded, d):
    """The code of a byte depends on its place and on the byte before it."""
    out, p = [], 0
    for j, b in enumerate(coded):
        out.append(b ^ ((j ^ d ^ (p >> 5)) & 3) * 51)
        p = b
    return out


def unturn(data, d):
    out, p = [], 0
    for j, u in enumerate(data):
        p = u ^ ((j ^ d ^ (p >> 5)) & 3) * 51
        out.append(p)
    return out


def payload(records, d):
    """The payload of a frame, or None. A record that was damaged is None."""
    if not 2 <= len(records) <= 33 or None in records:
        return None
    coded = unturn(records, d)
    x = coded[-2::-1]
    return x if check(x, d) == coded[-1] else None


def answer(x, s):
    y = []
    for a in x:
        i = (a >> 4) & 3
        y.append((a + s[i] - s[i - 1]) & 255)
        s[i] = (s[i] * 3 + 2 * a + 1) // 5
    return y


def words(y, x):
    """The answer for the chip: its coded bytes in pairs of bits, each pair with the number it is turned by."""
    data, out = turn(y[::-1] + [check(y, 1)], 1), []
    for j, u in enumerate(data):
        h = sum(x[:1 + j % len(x)])
        w = 0
        for place, i in enumerate((3, 2, 1, 0)):
            t = (u >> i & 1) | (u >> (i + 4) & 1) << 1
            w |= ((13 - h - 4 * (i % 2)) % 14 | t << 4) << 6 * place
        out.append(w | (j == len(data) - 1) << 24 | -h % 14 << 25)
    return out


class Device:
    """What the processor remembers: the state, and the frame that is coming in."""

    def __init__(self):
        self.s = [0, 64, 128, 192]
        self.z = None               # the receipt we are waiting for
        self.kind = None            # what the frame may be: 0 a request, 2 a receipt, None nothing
        self.records = []

    def word(self, w):
        """One word of the chip. Returns the words of an answer, or None."""
        flag = {name: w >> DEFINES[name] & 1 for name in ("ARMED", "RWIN", "LIVE", "TXON", "GOOD", "K8", "K9")}
        pause, single = w >> 8 & 1, not w >> 29
        code = ~w >> 9 & 0xFFFFF
        if not pause:
            self.record(code if flag["GOOD"] and single else None, 7 + flag["K8"] + flag["K9"], flag["LIVE"])
            return None
        symbol = code & 15 if single else None
        if flag["TXON"]:
            kind, self.kind = self.kind, None
            if kind == 0 and flag["LIVE"] and symbol == 4:
                return self.request()
            if kind == 2 and flag["LIVE"] and symbol == 8:
                self.receipt()
            return None
        self.kind, self.records = None, []
        if not flag["LIVE"]:                            # that was a leader
            if symbol == 0 and flag["ARMED"]:
                self.kind = 0
            elif symbol == 3 and flag["RWIN"] and self.z is not None:
                self.kind = 2
            if self.kind != 2:
                self.z = None
        return None

    def record(self, code, k, live):
        if self.kind is None:
            return
        if not live or (k != 7 and self.kind == 2):
            self.kind = None
            return
        u = None
        if code is not None:                            # the symbols are in the order they came
            t = [code >> 16 & 3, code >> 12 & 3, code >> 8 & 3, code >> 4 & 3]
            u = sum((v & 1) << i | (v >> 1) << (i + 4) for i, v in enumerate(t))
        r = self.records
        if k == 7:
            r.append(u)
        elif len(r) < k - 7:
            self.kind = None
        elif k == 8:
            r[-1] = u
        else:
            r[-2:] = [u, r[-2]]

    def request(self):
        x = payload(self.records, 0)
        if x is None:
            return None
        y = answer(x, self.s)
        self.z = (x[0] + 7 * y[-1] + len(x)) % 256
        return words(y, x)

    def receipt(self):
        z, self.z = self.z, None
        if payload(self.records, 2) == [z]:
            k = z % 4
            self.s = self.s[k:] + self.s[:k]
            self.s[0] ^= z


def serve(desk):
    host, device = desk.host, Device()
    txf, rxf = R.sm_reg(CLASSES, R.SM_TXF), R.sm_reg(SYMBOLS, R.SM_RXF)
    while True:
        while not desk.interrupt():
            desk.run(1)
        got = [host.bus.read(rxf)]
        if desk.interrupt():        # many short damaged records: two words at a time. An empty queue gives 0
            got += host.bus.read_stream(rxf, 2)
        send = None
        for w in got:
            send = (device.word(w) if w else None) or send
        if send:
            host.bus.write_stream(txf, send[:4])
            for w in send[4:]:
                while not host.bus.poll() >> 4 + CLASSES & 1:
                    pass
                host.bus.write(txf, w)
