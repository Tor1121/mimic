"""Porcelain, the device. Wires A, B, C are pads 0, 1, 2.

Machine 0  judge   measures every run of the request and walks through the grammar of the frame
Machine 1  bytes   measures the gaps in the pulses again, only for their value, and makes bytes
Machine 2  answer  starts the answer and makes all its runs from plain bytes
Machine 3  pause   finds 20 us of idle, and the first fall after it

The processor gets bytes, a mark in front of each message and one sign, "this message ended
properly" (output pad 12). It calculates check, state and answer, and hands over plain bytes.
It never learns a level or a time. REPORT.md has the reasons.

All numbers of clocks are at 48 MHz: 31.2 clocks are 650 ns. Comments at the right give the clock
of an instruction, counted from the one that first saw the present run.
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

# How the machines see the wires with `mov x, pins`: A + 2 B + 4 (C is low). Idle is 3, both low is 0,
# only A low is 2, only B low is 1.
SOURCE = """
.program judge              ; machine 0. X: the wires now. Y: the wires in this run. OSR: the state
public accept:
    irq set 6               ; 22. A right message has ended: to machine 2
    set pins, 1             ;     and to the processor
public dead:
    wait 1 irq 7            ; 3.  The first fall after a pause
    set pins, 0
    mov osr, null           ;     state 0
    mov y, pins
    jmp again [2]           ; 7
edge:                       ; a change at a time that is right for some length
    mov y, x [7]            ; 2
again:
    mov x, pins             ; 10  a change now is a run that is too short
    jmp x!=y dead
.wrap_target                ; once for each 650 ns: at 12, 43, 74 ...
    in osr, 7               ; 12
    in y, 3
    push [5]                ; 14  ask the store: this state, these wires?
    pull                    ; 20  what to do, and the new state
    out pc, 5
public go:
    mov x, pins             ; 22
    jmp x!=y dead [5]
    mov x, pins             ; 29 + 31 n
    jmp x!=y dead
    mov x, pins             ; 31 + 31 n: from here a change is an edge ...
    jmp x!=y edge
    mov x, pins
    jmp x!=y edge
    mov x, pins
    jmp x!=y edge
    mov x, pins
    jmp x!=y edge
    mov x, pins
    jmp x!=y edge
    mov x, pins             ; ... to 41 + 31 n
    jmp x!=y edge
.wrap

.program bytes              ; machine 1
start:
    wait 1 irq 7            ; the first fall after a pause
    mov isr, ~null
    push                    ; the mark: a new message begins
idle:
    set y, 31               ; until both wires are low, at most 320 clocks (leader and first gap: 296)
i1: mov x, pins
    jmp !x both
    jmp y-- i1 [7]
    jmp start               ; the seal, or a message that broke off
both:
    mov x, pins
    jmp !x both
    set y, 3 [31]           ; 2   one wire is up: for how long?
count:
    nop [15]                ; 34 + 31 v
    mov x, pins             ; 50 + 31 v
    jmp !x value
    jmp y-- count [12]
    jmp start
value:
    in y, 2                 ; 3 - v. The fourth one sends the byte (every bit inverted)
second:
    mov x, pins
    jmp !x second
    jmp idle

.program answer             ; machine 2. ISR: the wire that stays low in the next gap, 2 is C, 1 is B
start:
    wait 1 irq 6            ; a right message has ended
    set x, 3
a:  jmp x-- a [31]
    out y, 1                ; from the processor: answer, or stay silent,
    out x, 7                ; and how many times 32 clocks more to wait
    jmp !y start
t:  jmp x-- t [31]
    set x, 10               ; leader: C low for 282
    mov isr, x
    mov pindirs, x [6]
l:  jmp x-- l [24]
    mov pindirs, null [31]  ; gap: 33, with the jump at `more`
.wrap                       ; to `more`
group:
    mov pindirs, ~null [31] ; both low: 34
    out y, 1
    out x, 1                ; v = Y + 2 X
    mov pindirs, isr [31]   ; one low: 35 + 31 v
    jmp !y g1 [1]
    nop [30]
g1: jmp !x g2
    nop [31]
    nop [29]
g2: mov pindirs, ~null [31] ; both low: 34
    mov isr, ~y
    in y, 1                 ; v even: C, v odd: B
    mov pindirs, null [31]  ; idle: 35 + 31 (v % 2)
    jmp !y more [1]
    nop [30]
.wrap_target
more:
    jmp !osre group         ; the queue refills OSR by itself: empty means that was the last byte
    set x, 13               ; seal: B low for 378
    mov pindirs, x [13]
s:  jmp x-- s [25]
    mov pindirs, null       ; this is word 31, so the next one is word 0

.program pause              ; machine 3
public power:               ; the machines start 38 clocks before the wires have power
    set y, 3 [31]
    nop [6]
busy:
    mov osr, null
    mov x, pins             ; 0
    jmp x!=y busy
quiet:                      ; 28 times 34 clocks
    out null, 1 [6]         ; 2
    mov x, pins             ; 9
    jmp x!=y busy [9]
    mov x, pins             ; 20
    jmp x!=y busy [9]
    mov x, pins             ; 31
    jmp x!=y busy [1]
    jmp !osre quiet [1]     ; 34
    nop [1]                 ; 954
    mov x, pins             ; 956 the last look that can say "too early"
    jmp x!=y busy
.wrap_target
    mov x, pins             ; 958
    jmp x!=y begin
.wrap
begin:
    irq set 7               ; 2 clocks after the look that saw the fall
    jmp busy
"""

IDLE, ONLY_A, ONLY_B, BOTH = 3, 2, 1, 0


def grammar():
    """The frame as a table: (state, wires) -> state, one step for each 650 ns of a run.

    State 0 is the start of a message. A group remembers its number in the byte and the parity of
    the group before, so the wire that must stay low is checked as well as the length of every run."""
    single = (ONLY_A, ONLY_B)
    step = {}

    def run(before, wires, *names):
        for name in names:
            step[before, wires] = name
            before = name

    run("start", ONLY_A, *(("leader", i) for i in range(1, 9)))
    run(("leader", 8), IDLE, "gap")
    step["gap", BOTH] = ("first", 0, 0)
    for g in range(4):
        for p in (0, 1):
            run(("first", g, p), single[p], *(("cut", g, p, v) for v in range(4)))
            for v in range(4):
                step[("cut", g, p, v), BOTH] = ("second", g, v % 2)
            # p is now the parity of this group: idle for one unit or two
            run(("second", g, p), IDLE, *(("rest", g, p, i) for i in range(1 + p)))
            step[("rest", g, p, p), BOTH] = ("first", (g + 1) % 4, p)
    for p in (0, 1):
        step[("rest", 3, p, p), ONLY_B] = ("seal", 1)
    run(("seal", 1), ONLY_B, *(("seal", i) for i in range(2, 13)))
    step[("seal", 12), IDLE] = "accepted"
    return step


def table(judge):
    """1,024 words: address = state * 8 + wires, word = new state * 32 + where the judge goes on."""
    step, place = grammar(), judge.public
    number = {"start": 0}
    for name in step.values():
        number.setdefault(name, len(number))
    assert len(number) <= 128
    words = [place["dead"]] * 1024
    for (state, wires), name in step.items():
        words[number[state] << 3 | wires] = number[name] << 5 | place["accept" if name == "accepted" else "go"]
    return words


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble(SOURCE)
    for sm, name in enumerate(("judge", "bytes", "answer", "pause")):
        host.load_program(p[name], sm)
    host.store_write(0, table(p["judge"]))
    host.pio_compat(outputs=False, pad_inputs=True)     # `mov x, pins` sees the pads and no flags
    bus.write(R.PAD_IN_INV, 0b1100)                     # C, and pad 3, which nobody uses

    judge = SMConfig.for_program(p["judge"]).set_in_pins(0).set_set_pins(12, 1)
    judge.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    data = SMConfig.for_program(p["bytes"]).set_in_pins(0).set_in_shift(True, True, 8)
    data.set_fifo_join("rx").set_host_width(16, rx_top=True)
    answer = SMConfig.for_program(p["answer"]).set_out_pins(1, 2).set_in_shift(False, False, 32)
    answer.set_out_shift(True, True, 8).set_fifo_join("tx").set_host_width(8)
    pause = SMConfig.for_program(p["pause"]).set_in_pins(0).set_out_shift(True, False, 28)
    host.sm_init(0, judge, p["judge"].public["dead"])
    host.sm_init(1, data)
    host.sm_init(2, answer)
    host.sm_init(3, pause, p["pause"].public["power"])
    host.look_up(0)
    bus.write(R.INTE, 1 << 1)                           # the interrupt pin: a word from machine 1
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def pack(x):
    c = sum(a ^ (85 if j % 2 else 170) for j, a in enumerate(x)) % 256
    r = (len(x) + 1) // 2
    return x[:r] + [c] + x[r:]


def unpack(coded):
    """The payload, or None if the number of bytes or the check is wrong."""
    n = len(coded) - 1
    if not 1 <= n <= 32:
        return None
    r = (n + 1) // 2
    x = coded[:r] + coded[r + 1:]
    return x if pack(x) == coded else None


def operate(s, x):
    y = []
    for a in x:
        if a < 128 and len(s) < 8:
            s.append(a)
            y.append(len(s) + a)
        else:
            y.append(a ^ (s.pop() if s else 255))
    return y


def serve(desk):
    host, queue = desk.host, R.sm_reg(2, R.SM_TXF)
    s, coded, ended = [], [], True
    while True:
        desk.run(1)
        if desk.interrupt():
            word = host.get(1)
            if word & 255:                      # the mark in front of a message
                coded, ended = [], False
            else:
                coded.append(word >> 8 ^ 255)
        elif desk.flag(12) and not ended:       # the chip found every run and the whole frame right
            ended = True
            x = unpack(coded)
            if x is None:
                host.put(2, 0)                  # stay silent
                continue
            late = 3 if x[-1] >= 128 else 0     # 3 * 32 clocks are 2000 ns
            send = [1 | late << 1] + pack(operate(s, x))
            bus = host.bus
            bus.write_stream(queue, send[:8])
            for b in send[8:]:
                while not bus.poll() >> 6 & 1:  # the status byte: room in the queue of machine 2?
                    pass
                host.put(2, b)
