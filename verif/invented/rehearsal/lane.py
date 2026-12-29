"""Practice Lane. The chip measures every run, checks the grammar of the frame, turns
bursts into bytes and sends the answer. The host sees bytes and calculates the reply."""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

SOURCE = """
.program judge              ; machine 0: one table look-up per run
public low:                 ; how long is the wire low?
    mov x, y
l1: jmp pin edge
    jmp x-- l1
edge:
    in osr, 3               ; the state of the frame
    in x, 8                 ; 255 minus half the clocks
    push block              ; the store holds the rules
    pull block
    out pc, 5               ; what to do now; the new state stays in OSR
public high:                ; how long is it high?
    mov x, y
h1: jmp pin h2
    jmp edge
h2: jmp x-- h1
    jmp edge
public lead:                ; the leader is right
    irq set 7
    jmp high
public done:                ; the last low is right
    irq set 5
    irq set 6
public ignore:
    wait 1 irq 4            ; a full idle time
    wait 0 pin 0
    mov osr, null
    jmp low

.program idle               ; machine 3: one flag per idle time
again:
    set x, 1
    wait 1 pin 0
    wait 0 pin 0            ; the timeout leaves from here
    jmp again
public timeout:
    jmp pin quiet
    jmp again
quiet:
    jmp !x told
    irq set 4
    set x, 0
told:
    wait 0 pin 0
    jmp again

.program digits             ; machine 1: bursts to bytes, a 1 above each byte
public start:
    wait 1 irq 7
    irq clear 5
fresh:
    set x, 1
    mov isr, x
burst:
    set y, 3
    wait 0 pin 0            ; the timeout leaves from here
pulse:
    wait 1 pin 0
    set x, 2
d:  jmp x-- d [24]          ; 80 clocks after the rise: low again inside a burst
    jmp pin long
    jmp y-- pulse
public broken:              ; five pulses, or silence inside the frame
    mov isr, null
    push noblock
    jmp start
long:
    mov x, status           ; was that the end of the frame?
    jmp !x digit
    push noblock            ; 1 if the bytes are whole
    jmp start
digit:
    mov x, ~y
    in x, 2
    push iffull noblock
    mov x, isr
    jmp x-- burst
    jmp fresh

.program answer             ; machine 2, a tick is two clocks
.wrap_target
again:
    wait 1 irq 6
    set x, 31
w:  jmp x-- w [8]           ; no earlier than the sheet allows
    pull block              ; digits minus one, or all ones for no answer
    mov y, osr
    mov x, ~y
    jmp !x again
    pull block              ; the first bytes are here before the leader starts
    set pindirs, 1
    set x, 26
a:  jmp x-- a [7]
    set pindirs, 0 [31]
    nop [18]
digit:
    pull ifempty block
    out x, 2
pulse:
    set pindirs, 1 [26]
    set pindirs, 0 [25]
    jmp x-- pulse
    nop [26]
    nop [25]
    jmp y-- digit
    set pindirs, 1 [31]
    nop [31]
    nop [31]
    nop [30]
    set pindirs, 0
.wrap
"""

NS = 1000 / 48
# state: list of (shortest, longest in ns, handler, next state)
RULES = {
    0: [(7400, 7800, "lead", 1)],
    1: [(2100, 2350, "low", 2)],
    2: [(1000, 1280, "high", 3), (5100, 5500, "done", 0)],
    3: [(1000, 1280, "low", 4), (3200, 3600, "low", 2)],
    4: [(1000, 1280, "high", 3)],
}
START = {0: 4, 1: 13, 2: 10, 3: 11, 4: 11}     # clocks of a run before its count begins, measured


def table(program):
    entry = [program.symbols["ignore"]] * 2048
    for state, rules in RULES.items():
        for lo, hi, handler, after in rules:
            for count in range(256):
                clocks = START[state] + 2 * count
                if lo - 60 <= clocks * NS <= hi + 60:
                    entry[state << 8 | 255 - count] = program.symbols[handler] | after << 5
    return entry


def check(coded, d):
    n = coded[0] if coded else 0
    x = coded[1:-1]
    return x if 1 <= n <= 32 and len(coded) == n + 2 and coded[-1] == (173 + n + 7 * d - sum(x)) % 256 else None


def reply(x):
    y = [(5 * b + 3 * (i + 1)) % 256 for i, b in enumerate(x)]
    return [len(y), *y, (173 + len(y) + 7 - sum(y)) % 256]


def setup(desk):
    host = desk.host
    p = assemble(SOURCE)
    for sm, name in enumerate(("judge", "digits", "answer", "idle")):
        host.load_program(p[name], sm)
    rules = table(p["judge"])
    host.store_write(0, [rules[i] | rules[i + 1] << 8 for i in range(0, 2048, 2)])
    judge = SMConfig.for_program(p["judge"]).set_in_pins(0).set_jmp_pin(0)
    judge.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    digits = SMConfig.for_program(p["digits"]).set_in_pins(0).set_jmp_pin(0)
    digits.set_in_shift(False, False, 8).set_fifo_join("rx").set_status_irq(5).set_host_width(16)
    digits.set_watchdog_ticks(p["digits"].symbols["broken"], 1000)
    answer = SMConfig.for_program(p["answer"]).set_set_pins(0, 1).set_clkdiv(2)
    answer.set_out_shift(False, False, 32).set_fifo_join("tx")
    idle = SMConfig.for_program(p["idle"]).set_in_pins(0).set_jmp_pin(0)
    idle.set_watchdog_ticks(p["idle"].symbols["timeout"], 2290)
    host.sm_init(0, judge, p["judge"].symbols["ignore"])
    host.put(0, 255)
    host.sm_exec(0, isa.encode_pull())
    host.sm_exec(0, isa.encode_mov(isa.MOVD_Y, 0, isa.SRC_OSR))
    host.sm_exec(0, isa.encode_jmp(0, p["judge"].symbols["ignore"]))
    host.look_up(0, bytes=True)
    host.sm_init(1, digits)
    host.sm_init(2, answer)
    host.sm_init(3, idle)
    host.enable_in_sync(15)


def serve(desk):
    host = desk.host
    coded = []
    while True:
        if not host.bus.poll() & 2:          # the status byte: a word from machine 1?
            continue
        word = host.get(1)
        if word >= 256:
            coded.append(word & 255)
            continue
        x = check(coded, 0) if word == 1 else None
        if x is not None:
            y = reply(x)
            count = 4 * len(y) - 1
            y += [0] * (-len(y) % 4)
            words = [count] + [int.from_bytes(bytes(y[i:i + 4]), "big") for i in range(0, len(y), 4)]
            host.bus.write_stream(R.sm_reg(2, R.SM_TXF), words[:8])     # the queue holds eight
            for w in words[8:]:
                host.put_blocking(2, w)
        elif word:
            host.put(2, 0xFFFFFFFF)
        coded = []
