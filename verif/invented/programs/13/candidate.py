"""Snowcap, the device. The chip judges every run, makes bytes and sends the answer.
The processor sees bytes and two signs of the chip, and calculates the reply.

Machine 0  judge   measures every run and looks up in the store whether it is legal
Machine 1  bytes   turns masks and lengths into bytes, checks the order of the gaps
Machine 2  listen  measures the leader again, then the seal, to the clock
           send    (another page of the same machine) sends the answer
Machine 3  edges   tells the others when a run begins, finds 20 us of idle, checks the masks

Flags: 4 "20 us of idle are over" (until the next leader), 5 "a run has ended",
7 the same 13 clocks later (machine 0 starts to count there), 6 "all runs were right up to the seal".
The pads are inverted inside the chip: 1 is a wire that is low. Input 26 is "all three low",
input 30 is "all three high". Numbers of clocks are at 48 MHz (20.83 ns).
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

LISTEN, SEND = 0, 1         # pages of machine 2

JUDGE = """
.program judge
    jmp ignore              ; 0 to 7: what the store can answer
public seal:
    jmp closing
public mask:                ; one unit is expected, and a longer run can only be the seal
    set x, 12
    jmp loop
public body:
    mov x, y                ; 62
loop:
    jmp pin edge
    jmp x-- loop
    irq set 7               ; too long: no edge will raise it
edge:
    irq clear 5
    in osr, 5               ; what is expected now, and the class of the leader
    in x, 6                 ; the length. 63: too long
    push
    pull
    wait 1 irq 7            ; 13 clocks after the edge, whenever the answer came
    out pc, 3
closing:
    irq set 6
c:  mov osr, pins           ; from here only mask 4 until the wires are high
    out x, 2
    jmp pin gone
    jmp !x c
gone:
    nop [31]                ; machine 2 has taken flag 6 by now if the seal was right
    irq clear 6
ignore:
    wait 1 gpio 20          ; 20 us of idle
    irq clear 7
    wait 1 irq 7            ; the leader began 13 clocks ago
    irq clear 5
    set x, 31
    mov osr, x
    set x, 12
d:  jmp x-- d [15]
    jmp body
"""

BYTES = """
.program bytes
public timeout:             ; 31 clocks of waiting for a mask
    jmp y-- w               ; one unit more
over:
.wrap_target                ; the seal, or a run that is much too long
    mov isr, ~x             ; FFFF: the bytes are whole. FFFE: they are not
    push noblock
dead:
    mov y, status           ; until 20 us of idle are over
    jmp !y dead
l0: jmp pin l0
l1: jmp pin first
    jmp l1
first:
    set x, 0 [31]           ; X: 0 for the first half of a byte
short:                      ; a gap of one unit
    nop [14]
    jmp pin over            ; it is longer
group:
    mov osr, pins
    out y, 3
    jmp y-- a
a:  in y, 2                 ; mask less one
    set y, 0
    wait 1 gpio 26
    irq set 5 [12]
    irq set 7
    set y, 3 [5]
w:  wait 0 gpio 26          ; the timeout comes 51 clocks after the start, then every 32
    in y, 2                 ; 3 less the units after the first
    jmp pin fine
    set x, 1                ; all three must rise at once
    jmp over
two:
    set x, 0 [31]
    jmp group
half:
    set x, 1
    jmp short
fine:
    jmp !x half [30]
    nop [15]
    jmp pin two             ; a gap of two units
.wrap                       ; it is shorter
"""

EDGES = """
.program edges
again:
    wait 1 gpio 30
    irq set 5 [12]          ; a gap begins
    irq set 7
    wait 0 gpio 30          ; the timeout leaves from here
.wrap_target
    irq set 5               ; a mask begins
    mov osr, pins [11]
    irq set 7
    out x, 3
    mov y, status
    jmp !y body
    irq clear 4             ; it is the leader
    jmp x-- l
l:  jmp !x again            ; and has the mask 1
    jmp kill
body:
    mov osr, pins           ; 16 clocks after the first look
    out y, 3
    jmp x!=y kill
    mov osr, x
    out y, 2
    out x, 1
    jmp !x again            ; masks 1 to 3
    jmp !y again            ; mask 4
kill:
    irq set 5               ; an end much too early: machine 0 gives up
    jmp again
public timeout:
    jmp pin quiet
    jmp again
quiet:
    irq set 4
q:  jmp pin q
.wrap
"""

LISTENER = """
.program listen
.side_set 1
    wait 1 gpio 20       side 0
i:  jmp pin i            side 0
    set x, 12            side 0 [1]  ; the leader began a clock ago
d:  jmp x-- d            side 0 [15]
    mov y, ~null         side 0
l:  jmp pin e            side 0      ; is the leader over? At the clocks 212, 214 ...
    jmp y-- l            side 0
e:  mov isr, status      side 0      ; all ones: it was over a clock before
group:
    wait 0 gpio 30       side 0 [15] ; the timeout leaves for the start after 300 clocks
    nop                  side 0 [15]
    nop                  side 0 [14]
    mov osr, pins        side 0
    out x, 2             side 0
    jmp !x seal          side 0      ; only C is low after 48 clocks
    wait 1 gpio 30       side 0
    jmp group            side 0
ok: wait 1 irq 6         side 0      ; was every run before the seal right, and its mask always 4?
    set pins, SEND       side 1      ; pad 12: the message ended properly
seal:                                ; legal from 3m - 2 to 3m + 9 clocks for a leader of 2m,
    mov x, ~y            side 0      ; and from 3m - 4 to 3m + 8 for one of 2m - 1
s:  jmp x-- s            side 0 [2]
    mov x, isr           side 0
    jmp x-- t            side 0
    nop                  side 0 [1]
t:  set x, 15            side 0
r:  jmp x-- r            side 0 [15]
    jmp pin 0            side 0      ; ended too early
    mov x, isr           side 0 [9]
    jmp !x u             side 0
    nop                  side 0
u:  jmp pin ok           side 0
    jmp 0                side 0      ; too long
"""

SENDER = """
.program send
.side_set 1
    set x, 12            side 1
d:  jmp x-- d            side 1 [15]
    mov isr, null        side 1
    pull block           side 1      ; the number of bytes less one, or 0 for silence
    out y, 32            side 0
    jmp !y done          side 0
    set x, 1             side 0
    mov pindirs, x       side 0 [15] ; leader, 281 clocks: a unit is 650 ns
    set x, 15            side 0 [8]
a:  jmp x-- a            side 0 [15]
    mov pindirs, null    side 0 [15] ; 32
group:
    out x, 2             side 0 [13]
    mov x, ~x            side 0
    jmp x-- b            side 0
b:  mov pindirs, ~x      side 0 [15] ; 32: v + 1
    out x, 2             side 0 [15]
c:  mov pindirs, ~null   side 0 [15] ; 32 for each unit
    jmp x-- c            side 0 [15]
    mov pindirs, null    side 0
    mov isr, ~isr        side 0
    mov x, isr           side 0
    jmp !x whole         side 0 [5]
    nop                  side 0 [15] ; two units after the first half
    nop                  side 0 [15]
    jmp group            side 0 [6]
whole:
    jmp y-- group        side 0 [6]  ; one unit after the second
    set x, 4             side 0 [15]
    mov pindirs, x       side 0 [8]  ; seal, 377 clocks
    set x, 21            side 0 [15]
z:  jmp x-- z            side 0 [15]
    mov pindirs, null    side 0
done:
    set pins, LISTEN     side 0
"""


def table(answers):
    """2,048 bytes: [expected 0..3 and class, or 31][62 less the number of looks] -> next << 3 | what to do.
    A look at clock p (from the start of the run) finds an end seen at p - 1 or p, and a run
    that is seen to last N clocks lasted more than N - 1 and less than N + 1."""
    dead = 0
    entry = [dead] * 2048
    clock = 125 / 6

    def possible(p, lo, hi):            # can a run of lo to hi ns end in this look?
        return (p - 2) * clock < hi + 1 and lo - 1 < (p + 1) * clock

    MASK, SEVEN, GAP = 0, 1, 2
    # the leader: looks at the clocks 228, 230 ... 248: too short
    for c in range(9):                  # 249-250, 251-252 ... 265-266 clocks
        p = 250 + 2 * c
        units = [L // 8 for L in range(5200, 5528) if (p - 2) * clock < L < (p + 1) * clock]
        entry[31 << 6 | 62 - (p - 228) // 2] = (GAP * 9 + c) << 3 | answers["body"]
        for expected, ks, first, start, then, what in (
                (MASK, (1,), 17, 12, SEVEN, "body"), (SEVEN, (1, 2, 3, 4), 16, 62, GAP, "body"),
                (GAP, (1, 2), 16, 62, MASK, "mask")):
            row = (expected * 9 + c) << 6
            for looks in range(start + 1):
                p = first + 2 * looks
                if any(possible(p, k * u, k * u + 150) for k in ks for u in units):
                    entry[row | start - looks] = (then * 9 + c) << 3 | answers[what]
        entry[MASK * 9 + c << 6 | 63] = answers["seal"]
    return entry


def setup(desk):
    host, bus = desk.host, desk.host.bus
    names = {"LISTEN": LISTEN, "SEND": SEND}
    defines = "".join(".define %s %d\n" % item for item in names.items())
    p = assemble(defines + JUDGE + BYTES + EDGES + LISTENER + SENDER)
    rules = table(p["judge"].symbols)
    host.store_write(0, [rules[i] | rules[i + 1] << 8 for i in range(0, 2048, 2)])
    host.store_banks(host=1, pages=1)               # the other half of the store holds the pages
    host.store_page(LISTEN, p["listen"])
    host.store_page(SEND, p["send"])
    for sm, name in enumerate(("judge", "bytes", "listen", "edges")):
        host.load_program(p[name], sm)
    bus.write(R.PAD_IN_INV, 7)
    host.pin_match({0: 1, 1: 1, 2: 1})
    host.pin_match({0: 0, 1: 0, 2: 0}, second=True)

    judge = SMConfig.for_program(p["judge"]).set_in_pins(0).set_jmp_pin(21)
    judge.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    data = SMConfig.for_program(p["bytes"]).set_in_pins(0).set_jmp_pin(30).set_mov_status(False, 0).set_status_irq(4)
    data.set_in_shift(False, True, 8).set_out_shift(True, False, 32).set_fifo_join("rx").set_host_width(16)
    data.set_watchdog_ticks(p["bytes"].symbols["timeout"], 31)
    edges = SMConfig.for_program(p["edges"]).set_in_pins(0).set_jmp_pin(30).set_mov_status(False, 0).set_status_irq(4)
    edges.set_out_shift(True, False, 32).set_watchdog_ticks(p["edges"].symbols["timeout"], 942)
    talk = SMConfig.for_program(p["listen"]).set_wrap(0, 31)
    talk.set_in_pins(0).set_out_pins(0, 3).set_jmp_pin(30).set_set_pins(27, 5).set_sideset_pins(12)
    talk.set_mov_status(False, 0).set_status_irq(5).set_watchdog_ticks(0, 300)
    talk.set_in_shift(False, False, 32).set_out_shift(True, True, 32).set_fifo_join("tx")
    talk.extctrl |= 1 << R.EXTCTRL_PAGES_LSB

    host.sm_init(0, judge)
    host.put(0, 62)
    host.sm_exec(0, 0x80A0)                         # pull
    host.sm_exec(0, 0xA047)                         # mov y, osr
    host.sm_exec(0, 0)
    host.look_up(0, bytes=True)
    host.sm_init(1, data, p["bytes"].symbols["dead"])
    host.sm_init(2, talk)
    host.sm_init(3, edges)
    bus.write(R.INTE, 1 << 1)                       # the interrupt pin: a byte is waiting
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def check(x):
    return (sum((a | 1) * (j + 3) for j, a in enumerate(x)) ^ x[-1]) % 256


def received(word):
    """The chip shifts in, for each half byte, the low two bits and then the high two inverted."""
    return (word >> 6 & 3 | (~word >> 4 & 3) << 2) << 4 | word >> 2 & 3 | (~word & 3) << 2


def serve(desk):
    host = desk.host
    send = R.sm_reg(2, R.SM_TXF)
    state = [12, 34, 56]
    coded, whole, closed, told = [], False, True, False
    while True:
        desk.run(1)
        if desk.interrupt():                        # a byte, or how the bytes ended
            word = host.get(1)
            if word > 255:
                whole, closed = word == 0xFFFF, True
                continue
            if closed:
                coded, closed = [], False
            coded.append(received(word))
        elif not desk.flag(12):
            told = False
        elif closed and not told:                   # every run and the seal were right
            told = True
            x = coded[1:]
            if not whole or not 1 <= len(x) <= 32 or check(x) != coded[0]:
                host.put(2, 0)
                coded, whole = [], False
                continue
            y = []
            for a in x:
                y.append(a ^ state.pop(0))
                state.append(a)
            out = [b >> 4 | (b & 15) << 4 for b in [check(y), *y]]      # the first half goes out first
            words = [len(y)] + [int.from_bytes(bytes(out[i:i + 4]), "little") for i in range(0, len(out), 4)]
            host.bus.write_stream(send, words[:2])  # enough to begin
            if words[2:]:
                host.bus.write_stream(send, words[2:8])
            for w in words[8:]:
                host.put_blocking(2, w)
            coded, whole = [], False
