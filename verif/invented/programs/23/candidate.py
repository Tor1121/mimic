"""Chalk Garden (sheet 23), the device's side. The chip measures every low and high, checks
the grammar of the frame, turns runs into bytes, says when a message ended properly, and
makes and times every edge of the answer. The processor sees bytes and signs, and calculates.

Machine 0  judge    one table look-up per run: is this run legal here, and what comes next?
Machine 1  bytes    three bits a group, checked and packed; signs to the processor and to machine 2
Machine 2  answer   waits, sends the leader, the groups and the seal
Machine 3  pause    finds 20 us of high; changes pad 12 when a leader or a seal has begun

All numbers of clocks are at 48 MHz, 20.83 ns.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

# Flags: 0 the bit, 1 "a bit is there" (0 to 1), 2 "answer" (1 to 2), 4 "a full pause" (3 to 0),
# 5 "the seal was right" (0 to 1), 7 "the leader was right" (0 to 1).
SOURCE = """
.program judge              ; machine 0
public low:                 ; how long is the wire low?
    mov x, y                ; Y is always 255
l1: jmp pin edge
    jmp x-- l1
edge:
    in osr, 3               ; the state: which run of the frame is this?
    in x, 8                 ; 255 minus half the clocks
    push block              ; the store holds the rules
    pull block
    out pc, 5               ; what to do now; the next state stays in OSR
public high:                ; how long is it high?
    mov x, y
h1: jmp pin h2
    jmp edge
h2: jmp x-- h1
    jmp edge
public lead:
    irq set 7
    irq set 1
    jmp high
public gap:                 ; the gap is right. All ways to `low` take the same time
    jmp low [3]
public low1:                ; a low of one unit
    irq clear 0
    jmp ls
public low2:                ; a low of two units
    irq set 0 [1]
ls: irq set 1
    jmp high
public high1:
    irq clear 0
    jmp hs
public high2:
    irq set 0 [1]
hs: irq set 1
    jmp low
public done:                ; the seal is right
    irq set 5
    irq set 1
public ignore:              ; after the end, or after anything illegal
    wait 1 irq 4            ; a full pause
    wait 0 pin 0
    mov osr, null

.program bytes              ; machine 1. IN and OUT shift right
start:                      ; a new message
    irq clear 7
    set x, 1
    in x, 16                ; the sign START
    push noblock
.wrap_target
    set y, 11
bit:
    wait 1 irq 1
    jmp pin start
    mov x, status
    jmp x-- end
    in pins, 1
    jmp y-- bit
    mov osr, isr            ; four groups: first low, first high, second high
    mov isr, null
    out null, 20
group:
    out x, 1
    in x, 1
    out x, 1
    in x, 1
    out y, 1
    jmp x!=y fine           ; the second high must be the other one
    jmp bad
fine:
    jmp !osre group
    push noblock            ; a byte
.wrap
end:
    irq clear 5
    set x, 11
    jmp x!=y bad            ; the seal came inside a byte
    in x, 16                ; the sign END
    push noblock
    irq set 2
bad:
    wait 1 irq 1            ; nothing more until the next leader
    jmp pin start
    jmp bad

.program answer             ; machine 2, a tick is two clocks. A word holds a byte: four times 0, v%2, v//2
.wrap_target
again:
    wait 1 irq 2 [31]       ; the message ended properly
    mov x, status [31]
    jmp x-- again           ; the processor has no answer: silence
    pull block [10]
    out x, 12               ; T, chosen by the processor: 0 or 84 ticks more
t:  jmp x-- t
    set pindirs, 1          ; the leader: 142 ticks
    set x, 27
a:  jmp x-- a [4]
    set pindirs, 0 [11]     ; 17
group:
    pull ifempty block
    out x, 1
    jmp x-- seal
    out x, 1
    out y, 1
    set pindirs, 1 [15]     ; one unit is 17 ticks, two are 33
    jmp !x p1
    nop [15]
p1: set pindirs, 0 [15]
    jmp !y p2
    nop [15]
p2: set pindirs, 1 [15]
    jmp x-- p3
    nop [15]
p3: set pindirs, 0 [10]
    jmp y-- group
    jmp group [15]
seal:
    set x, 29 [1]
    set pindirs, 1 [8]      ; 189
e:  jmp x-- e [5]
    set pindirs, 0
.wrap

.program pause              ; machine 3
low:
    set x, 31 [9]
s:  jmp pin start
    jmp x-- s
    mov y, ~y               ; longer than any run of a byte: a leader or a seal has begun.
    mov pins, y             ; Pad 12 changes once to say so, and says nothing about the end
stuck:
    wait 1 pin 0
public start:
    wait 0 pin 0            ; the timeout leaves from here
    jmp low
public timeout:
    jmp pin quiet
    jmp stuck
quiet:
    irq clear 5             ; left over if machine 1 had given the message up before its seal
    irq set 4
q:  jmp pin q
    jmp low
"""


def spread(b):
    """A byte as the answer machine wants it: before each pair of bits, lowest pair first, a 0."""
    return sum((b >> 2 * g & 3) << 3 * g + 1 for g in range(4))


CLOSE = 1                   # the word that asks for the seal

NS = 1000 / 48
ONE, TWO = (650, 800), (1300, 1450)
# state: list of (shortest, longest in ns, handler, next state)
RULES = {
    0: [(5200, 5350, "lead", 1)],
    1: [(*ONE, "gap", 2)],                                              # the gap after the leader
    2: [(*ONE, "low1", 3), (*TWO, "low2", 4), (7800, 7950, "done", 0)],
    3: [(*ONE, "high1", 5), (*TWO, "high2", 5)],                        # the first low was one unit
    4: [(*ONE, "high1", 6), (*TWO, "high2", 6)],                        # it was two
    5: [(*TWO, "high", 7)],                                             # so the second must be two
    6: [(*ONE, "high", 7)],                                             # or one
    7: [(*ONE, "high1", 2), (*TWO, "high2", 2)],                        # machine 1 compares the highs
}
START = {0: 2.5, 1: 13, 2: 15, 3: 14, 4: 14, 5: 15, 6: 15, 7: 10}   # clocks of a run before its count begins, measured


def table(program):
    entry = [program.symbols["ignore"]] * 2048
    for state, rules in RULES.items():
        for lo, hi, handler, after in rules:
            for count in range(256):
                clocks = START[state] + 2 * count
                if lo - 50 <= clocks * NS <= hi + 50:
                    entry[state << 8 | 255 - count] = program.symbols[handler] | after << 5
    return entry


def check(x):
    return (sum((a % 16) ** 2 + (a // 16) ** 3 for a in x) + len(x)) % 256


def unpack(coded):
    """The payload, or None if the length or the check is wrong."""
    x = coded[:-1][::-1]
    return x if 1 <= len(x) <= 32 and coded[-1] == check(x) else None


def operate(x, s):
    y = []
    for a in x:
        t = a + s[0] + s[1]
        s = [t % 256, t // 256]
        y.append(s[0])
    return y, s


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble(SOURCE)
    for sm, name in enumerate(("judge", "bytes", "answer", "pause")):
        host.load_program(p[name], sm)
    rules = table(p["judge"])
    host.store_write(0, [rules[i] | rules[i + 1] << 8 for i in range(0, 2048, 2)])

    judge = SMConfig.for_program(p["judge"]).set_in_pins(0).set_jmp_pin(0)
    judge.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    data = SMConfig.for_program(p["bytes"]).set_in_pins(16).set_jmp_pin(23)
    data.set_in_shift(True, False, 32).set_out_shift(True, False, 32).set_fifo_join("rx")
    data.set_mov_status(False, 0).set_status_irq(5).set_host_width(16, rx_top=True)
    answer = SMConfig.for_program(p["answer"]).set_set_pins(0, 1).set_clkdiv(2).set_mov_status(False, 1)
    answer.set_out_shift(True, False, 12).set_fifo_join("tx").set_host_width(16)
    pause = SMConfig.for_program(p["pause"]).set_in_pins(0).set_jmp_pin(0).set_out_pins(12, 1)
    pause.set_watchdog_ticks(p["pause"].symbols["timeout"], QUIET)

    host.sm_init(0, judge, p["judge"].symbols["ignore"])
    host.put(0, 255)
    host.sm_exec(0, isa.encode_pull())
    host.sm_exec(0, isa.encode_mov(isa.MOVD_Y, 0, isa.SRC_OSR))
    host.sm_exec(0, isa.encode_jmp(0, p["judge"].symbols["ignore"]))
    host.look_up(0, bytes=True)
    host.sm_init(1, data)
    host.sm_init(2, answer)
    host.sm_init(3, pause, p["pause"].symbols["start"])
    host.sm_set_pindirs(3, 1 << 12, 1 << 12)
    bus.write(R.INTE, 1 << 1)                       # the interrupt pin: machine 1 has a word
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


START_SIGN, END_SIGN = 1, 11
QUIET = 954


def serve(desk):
    host = desk.host
    queue = R.sm_reg(2, R.SM_TXF)
    state = [0, 0]
    got, decided, before = [], True, 0
    after = None                                    # the state after an answer that is in the queue
    rest = []                                       # what the queue had no room for yet
    while True:
        desk.run(1)
        if desk.interrupt():
            word = host.get(1)
            sign = word & 255
            if not sign:
                got.append(word >> 8)
            elif sign == START_SIGN:
                if after is not None:               # an answer nobody asked for: the message ended wrongly
                    host.sm_clear_fifos(2)
                got, decided, after, rest = [], False, None, []
                before = desk.flag(12)
            elif sign == END_SIGN:
                decided = True
                if after is not None:               # it ended properly, so it counts
                    state, after = after, None
        elif not decided and desk.flag(12) != before:   # the seal has begun: no more bytes
            decided = True
            x = unpack(got) if got else None
            if x is not None:
                y, after = operate(x, state)
                words = [84 * (len(x) % 2)] + [spread(b) for b in y[::-1] + [check(y)]] + [CLOSE]
                host.bus.write_stream(queue, words[:8])
                rest = words[8:]
        elif rest:
            room = 8 - host.tx_level(2)
            if room:
                host.bus.write_stream(queue, rest[:room])
                rest = rest[room:]
