"""Amber Stair, the device. Wire A (pad 0) brings the request, wire B (pad 1) takes the answer.

Machine 0  judge   measures every run of the request and looks up in the store whether it is legal at
                   this place for the U of this leader: durations, order, group check, seal
Machine 1  bytes   turns the first two runs of each group into bits and four pairs of bits into a byte
Machine 2  answer  turns the bytes of the answer into groups and makes every change of wire B
Machine 3  pause   finds 20 us of high, runs that are far too short, and the time to answer

The processor gets a word per byte, "a message begins" (0) and "the message ended properly" (1).
It undoes the packing, checks c, keeps the list s and hands over the bytes of the answer.
Without them machine 2 stays silent. Numbers of clocks are at 48 MHz, V is the first clock on
which the machines see a new level.
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

# Flags: 1 "it is time to answer", 4 and 6 "a fall after a pause" (for machines 0 and 1),
# 5 "the seal was right, and everything before it", 7 "a run was far too short".
SOURCE = """
.program judge              ; X counts, OSR holds the state, Y an instruction: "out null, 4 + class of U"
public seal:
    irq set 5
.wrap_target
public dead:                ; nothing counts until the next pause
    wait 1 irq 4            ; V+2 of the leader
    push                    ; ask for word 0 or 1: the state "leader"
    set y, lead             ; after the leader Y is executed as "jmp lead"
    set x, 1 [3]
    pull
    mov isr, x              ; the leader has a table of its own, from 256
    jmp enter
h2: jmp x-- high
    jmp dead                ; high for more than 530
high:
    jmp pin h2
    wait 0 gpio 26 [1]      ; pin 26 is wire A two clocks later: from here on we are at V+2 again
edge:
    in x, 8                 ; V+4
    push                    ; ask: what is a run of this length?
    out x, 5 [3]            ; (the answer may come a clock late when the processor uses the bus)
    pull                    ; bits 0 to 3 a code, bits 4 to 13 "legal" for each class of U
    in osr, 4
    mov exec, y             ; shift to the bit of our class
back:
    in osr, 1
    in x, 5
    push [4]                ; ask: what follows from code, legal and state?
    pull
enter:
    out x, 8                ; 255, or 0 for the end
    jmp !x end
    jmp pin high
low:                        ; first look at V+25
    jmp pin rise
    jmp x-- low
.wrap
rise:
    wait 1 gpio 26
    jmp edge
public lead:
    mov y, osr              ; the table of the leader holds the instruction for its class
    jmp back
end:
    out pc, 5               ; to seal or to dead

.program bytes              ; a 1 above each byte. The watchdog leads from every wait to start
public start:
    wait 1 irq 6
    mov isr, null
    push noblock            ; 0: a message begins
    wait 1 gpio 0           ; the end of the leader
fresh:
    set x, 1
    mov isr, x
group:
    wait 0 gpio 0 [21]
    set x, 31
a1: jmp pin a2              ; 32 looks, 4 clocks apart: 8 for each unit
    jmp x-- a1 [2]
    wait 1 irq 5            ; longer than 4 units: this must be the seal
    mov x, status           ; flag 7
    jmp x-- start
    push noblock            ; 1: it ended properly
    jmp start
a2: mov osr, x
    out null, 3
    in osr, 2 [17]          ; 3 - v%4
    set x, 31
b1: jmp pin b2
    jmp b3
b2: jmp x-- b1 [2]
    jmp start
b3: mov osr, x
    out null, 3
    in osr, 2               ; 3 - v//4
    wait 1 gpio 0           ; the third run is the business of machine 0
    push iffull noblock
    mov x, isr
    jmp !x fresh
    jmp group

.program answer             ; bits 0 to 7 a byte, bit 8 "another one follows"
.wrap_target
    pull block              ; nothing comes: stay silent
    wait 1 irq 1
    set x, 8                ; leader, 289 clocks: U is 668 or 669
long:
    set pindirs, 1
l:  jmp x-- l [31]
    set pindirs, 0 [29]     ; 34
    jmp !osre nibble
.wrap
nibble:
    mov isr, ~null
    set y, 1
    out x, 2
    set pindirs, 1          ; 32k + 2
a:  jmp y-- a0              ; Y counts the units of the first two runs
a0: jmp x-- a [30]
    out x, 2
    set pindirs, 0          ; 32k + 3
b:  jmp y-- b0
b0: jmp x-- b [30]
    in y, 2                 ; Y is ~(v%4 + v//4)
    mov x, ~isr
    set pindirs, 1 [1]      ; 32k + 2
c:  jmp x-- c [31]
    set pindirs, 0 [28]     ; 162, 166 before another byte, 161 before the seal
    set x, 3
d:  jmp x-- d [31]
    jmp !osre nibble
    out x, 1
    jmp !x last
    pull block
    jmp nibble
last:
    set pindirs, 1          ; seal, 388
    set x, 11
    jmp long

.program pause              ; follows every edge, also those that nobody else has time for
down:                       ; low
    set x, 11
d1: jmp pin early           ; for about 26 clocks: high again would be too soon
    jmp x-- d1
d2: jmp pin up
    jmp d2
early:
    irq set 7
up: set x, 12               ; high
h1: jmp pin h2
    irq set 7               ; low again too soon
    jmp down
h2: jmp x-- h1
    set y, 3
h3: set x, 31
h4: jmp pin h5
    jmp down
h5: jmp x-- h4 [1]
    jmp y-- h3
    irq set 1               ; high for 8.6 us: more than any run
    wait 0 gpio 0           ; the watchdog leaves from here after 20 us of high
    jmp down
public quiet:
    jmp pin quiet
    irq set 4
    irq set 6
    irq clear 5
    irq clear 7
    irq clear 1
    jmp down
"""

A, B = 0, 1
CLOCK = 125 / 6                         # ns
FIRST, FIRST_LEAD = 25, 15              # clocks from V to the first look at a run, and at the leader
WATCHDOG = 535                          # clocks machine 3 waits after its first 420: 19.92 to 19.97 us of high in all
D0, D1, D2, D3, FIVE, SEAL, NOTHING = range(8, 15)      # codes of a run
LEAD, GAP = 31, 30                      # states. The others: see follow()
UNITS = {D0: 1, D1: 2, D2: 3, D3: 4, FIVE: 5, SEAL: 12}


def lengths(first, looks):
    """True lengths in ns that end after so many looks: seen on one of two clocks, each edge up to a clock late."""
    last = first + 2 * looks
    return (last - 2) * CLOCK, (last + 1) * CLOCK


def classes():
    """Number of looks at a leader -> the values of U it can have."""
    found = {}
    for looks in range(256):
        lo, hi = lengths(FIRST_LEAD, looks)
        units = {length // 8 for length in range(650 * 8, 691 * 8) if lo < length < hi}
        if units:
            found[looks] = units
    return found


def follow(state, code):
    """The grammar. Groups are numbered by h: 0 the low half of a byte, 1 the high half."""
    digit = code - D0 if D0 <= code <= D3 else None
    if state == GAP:
        return 0 if code == D0 else None
    if state < 2:                                       # h: before v%4, or before the seal
        return 2 + 8 * state + digit if digit is not None else "seal" if state == 0 and code == SEAL else None
    if state < 18:                                      # 2 + 8h + v%4: before v//4.  6 + 8h + sum: before the check
        h, rest = divmod(state - 2, 8)
        if digit is None:
            return None
        if rest < 4:
            return 2 + 8 * h + 4 + (rest + digit) % 4
        return 18 + h if digit == rest - 4 else None
    if state < 20:                                      # 18 + h: before the long high
        return 1 - (state - 18) if code == FIVE else None
    return None


def table(dead, seal):
    out_null = 0x6060                                   # the instruction "out null, n" less n
    stop = dead << 8
    words = [NOTHING] * 256 + [15] * 256 + [stop] * 512
    kinds = classes()
    assert len(kinds) == 10
    units = {}
    for i, looks in enumerate(sorted(kinds)):
        words[256 + 255 - looks] = out_null | 4 + i
        units[4 + i] = kinds[looks]
    for looks in range(254):
        lo, hi = lengths(FIRST, looks)
        for code, k in UNITS.items():
            legal = sum(1 << bit for bit, us in units.items()
                        if any(k * u < hi and lo < k * u + 150 for u in us))
            if legal:
                assert words[255 - looks] == NOTHING
                words[255 - looks] = legal | code
    for bit in units:                                   # after the leader the count starts two clocks later
        words[bit << 6 | (bit & 1) << 5 | LEAD] = GAP << 8 | 254
    for state in range(LEAD):
        for code in range(D0, NOTHING):
            then = follow(state, code)
            if then is not None:
                words[code << 6 | 1 << 5 | state] = seal << 8 if then == "seal" else then << 8 | 255
    words[0] = words[1] = LEAD << 8 | 255               # 1: when a leader never ended, ISR still holds its 1
    return words


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble(SOURCE)
    for sm, name in enumerate(("judge", "bytes", "answer", "pause")):
        host.load_program(p[name], sm)
    dead, start = p["judge"].public["dead"], p["bytes"].public["start"]
    host.store_write(0, table(dead, p["judge"].public["seal"]))
    host.pio_compat(False, input_stage=True)            # pin 26 is then two clocks behind JMP PIN
    host.pin_match({A: 1})

    judge = SMConfig.for_program(p["judge"]).set_jmp_pin(A).set_in_pins(A)
    judge.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    data = SMConfig.for_program(p["bytes"]).set_jmp_pin(A).set_in_pins(A)
    data.set_in_shift(False, False, 8).set_out_shift(True, False, 32).set_fifo_join("rx").set_host_width(16)
    data.set_mov_status(False, 0).set_status_irq(7).set_watchdog_ticks(start, 600)
    answer = SMConfig.for_program(p["answer"]).set_set_pins(B, 1)
    answer.set_in_shift(False, False, 32).set_out_shift(True, False, 8).set_fifo_join("tx").set_host_width(16)
    pause = SMConfig.for_program(p["pause"]).set_jmp_pin(A).set_in_pins(A)
    pause.set_watchdog_ticks(p["pause"].public["quiet"], WATCHDOG)

    host.sm_init(0, judge, dead)
    host.sm_init(1, data, start)
    host.sm_init(2, answer)
    host.sm_init(3, pause)
    host.look_up(0)
    bus.write(R.INTE, 1 << 1)                           # the interrupt pin: machine 1 has a word
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def ordered(raw):
    """The chip shifts the pairs of a byte in lowest first, inverted."""
    raw ^= 0xFF
    return raw >> 6 | (raw >> 4 & 3) << 2 | (raw >> 2 & 3) << 4 | (raw & 3) << 6


def check(x, d):
    return (sum((a >> 4) + 17 * (a & 15) for a in x) + d) % 256


def unpack(coded):
    n = len(coded) - 1
    if not 1 <= n <= 32:
        return None
    half = (n + 1) // 2
    x = [0] * n
    x[::2], x[1::2] = coded[:half], coded[half + 1:]
    return x if coded[half] == check(x, 0) else None


def serve(desk):
    host, bus, txf = desk.host, desk.host.bus, R.sm_reg(2, R.SM_TXF)
    recent, coded = [], []
    while True:
        while not desk.interrupt():
            desk.run(1)
        word = host.get(1)
        if word >= 256:
            if len(coded) < 40:                         # 34 are already too many
                coded.append(ordered(word & 255))
            continue
        x = unpack(coded) if word == 1 else None
        coded = []
        if x is None:
            continue
        y = []
        for a in x:
            y.append(recent.index(a) if a in recent else a)
            recent = ([a] + [z for z in recent if z != a])[:6]
        send = y[::2] + [check(y, 1)] + y[1::2]
        words = [b | 256 for b in send[:-1]] + [send[-1]]
        bus.write_stream(txf, words[:8])                # the queue holds eight
        for w in words[8:]:
            while not bus.poll() >> 4 & 1 << 2:         # the status byte: is there room?
                pass
            bus.write_stream(txf, [w])
