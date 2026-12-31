"""Quince, the device. The chip measures every run against the unit of the leader, checks the
grammar of the frame, turns runs into bytes and sends every change of the answer. The processor
sees bytes and one sign, "the message ended properly", and calculates.

Machine 0  runs     the leader, and every run of 1 to 5 units: one look-up in the store per run
Machine 1  digits   counts units, makes bytes, checks where the long gaps and the seal are
Machine 2  answer   waits, then sends (a tick is two clocks)
Machine 3  pause    20 us of idle, and the seal: 12 units are one and a half leaders

Flags: 3 "send" (1 to 2), 4 "a message begins" (3 to 0), 5 "this message is damaged" (0 and 1 to 3),
6 "the seal is right and nothing is damaged" (3 to 1), 7 "a message begins" (0 to 1).
All numbers of clocks are at 48 MHz. "N clocks" of a run means N samples of the wire.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = False

SOURCE = """
.program runs               ; machine 0. Y: which unit the leader had, 0 to 6, or 7 before that is known
.wrap_target
public hold:
    set y, 7
    wait 1 irq 4            ; the first fall after a pause
    irq set 7 [LEAD]
public low_late:            ; the edge came a clock later than after the other entry
    nop
public low:
    mov x, ~null [LOW]
l:  jmp pin over
    jmp x-- l
over:
    in pins, 1              ; was it over a clock before that?
ask:
    in y, 3
    in x, 7
    push noblock [5]        ; the answer has come before the pull, also when the host is on the bus
    pull block
    out pc, 5
public high_late:
    nop
public high:
    out y, 3
    set x, 15
h:  jmp pin h2              ; a gap of one unit
    in pins, 1
    jmp ask
h2: jmp x-- h
    set x, LONG
g:  jmp pin g2
    jmp dead
g2: jmp x-- g [6]
    set x, 31
k:  jmp pin k2              ; a gap of five
    in pins, 1
    jmp ask
k2: jmp x-- k
public dead:
    irq set 5
.wrap

.program digits             ; machine 1
.wrap_target
public start:
    mov x, status
    jmp !x start            ; until a message begins
    irq clear 7
    set x, 31
led:
    jmp pin fresh
    jmp x-- led [8]
err:
    irq set 5
.wrap
fresh:
    mov isr, null
    push noblock            ; the word 0: a new message
byte:
    set y, 3
    in y, 1                 ; a 1 above each byte
group:
    wait 0 gpio 0           ; the timeout leaves from here
    set x, 3 [31]
    nop [DIGIT]
u:  jmp pin digit           ; 52, 84, 116 and 148 clocks after the fall
    jmp x-- u [30]
    set x, 3                ; longer than four units: the seal, only in place of a first group
    jmp x!=y err
s:  jmp pin ended
    jmp s
ended:
    wait 1 irq 6            ; or the timeout
    push noblock            ; the word 1: it ended properly
    irq set 3
    jmp start
digit:
    mov x, ~x
    in x, 2                 ; the fourth one sends the byte
    jmp y-- group
    wait 0 gpio 0           ; after the fourth group this has to time out
    jmp err
public late:                ; the gap is longer than one unit
    mov x, ~y
    jmp !x byte
    jmp err

.program answer             ; machine 2, a tick is two clocks, a unit is 16 ticks
.wrap_target
again:
    wait 1 irq 3
    set x, DELAY
w:  jmp x-- w [7]
    pull block              ; the number of bytes less one, or all ones for silence
    mov x, ~osr
    jmp !x again
    out y, 8
    set pindirs, 1          ; leader: 144
    set x, 8 [7]
a:  jmp x-- a [14]
    set pindirs, 0 [14]     ; 17
byte:
    pull block
group:
    out x, 2
    set pindirs, 1          ; 16 for each unit and 1
lo: jmp x-- lo [15]
    set pindirs, 0 [14]     ; 17
    jmp !osre group
    set x, 2 [15]           ; 83, before the seal 81
gap:
    jmp x-- gap [15]
    jmp y-- byte
    set pindirs, 1          ; seal: 194
    set x, 11
z:  jmp x-- z [15]
    set pindirs, 0
.wrap

.program pause              ; machine 3. OSR holds a number the host put there
public hunt:
    wait 1 gpio 0
.wrap_target
    wait 0 gpio 0           ; the timeout leaves from here
    jmp hunt
public timeout:
    jmp pin quiet
    jmp hunt
quiet:
    jmp pin quiet
    irq clear 5
    irq set 4
    mov isr, null
    mov y, ~null
    set x, HEAD
public begin:               ; nobody looks at the wire here: machine 0 measures the leader too
    jmp x-- begin [7]
f:  jmp pin rose            ; Y counts pairs of clocks down, ISR gets the odd one
    jmp y-- f
rose:
    in pins, 1
low:
    wait 0 gpio 0           ; the same timeout
    mov x, osr
b:  jmp pin low             ; a group
    jmp x-- b
    mov x, status           ; longer than any group. Is the message damaged?
    jmp x-- hunt
    mov y, ~y
    mov x, isr
    jmp x-- c
    nop
c:  set x, 5
d:  jmp pin hunt            ; three clocks here for two of the leader
    jmp y-- d [1]
v:  jmp pin inside          ; 13 clocks in which the seal may end
    jmp x-- v
    jmp hunt
inside:
    irq set 6
.wrap
"""
NUMBERS = dict(LEAD=4, LOW=5, LONG=10, DIGIT=15, HEAD=28, DELAY=23)   # delays; the last makes 8.4 us before an answer
IDLE = 955                  # ticks of waiting that make a pause
GAP = 84                    # and a long gap
BEGIN = 31                  # clocks more before machine 3 looks at the wire for the first time
SEAL = 171                  # pairs of clocks before a seal can end

CLOCK = 1000 / 48
# Clocks of a run when X still has its first value, measured on the model
FIRST = {"leader": 16, "low": 20, "one": 15, "five": 137}
BINS = (249, 252, 255, 258, 261, 263, 265, 267)     # leaders of these many clocks have the same Y


def table(p):
    """2,048 bytes: what to do after a run. The address is the odd clock, Y and the low seven bits of X.
    The answer is where to go on (five bits) and the new Y (three)."""
    entry = [p.symbols["dead"]] * 2048

    def rule(y, first, x0, legal, after, new):
        for x in range(x0, -1, -1):
            for high_before in (0, 1):
                early = high_before if after == "high" else 1 - high_before     # the edge came between two looks
                n = first + 2 * (x0 - x) - early
                if legal(n):
                    name = after + "_late" * (1 - early)
                    entry[high_before << 10 | y << 7 | x & 127] = p.symbols[name] | new(n) << 5

    def unit_of(n):
        return max([i for i in range(7) if BINS[i] <= n], default=0)

    rule(7, FIRST["leader"], 127, lambda n: 248 <= n <= 267, "high", unit_of)
    for y in range(7):
        shortest = max(5200, (BINS[y] - 1) * CLOCK) // 8
        longest = min(5527, BINS[y + 1] * CLOCK) // 8

        def fits(n, units):
            # a run of N clocks lasted up to 21 ns more or less. A bad one is at least 100 ns off its own unit
            lo, hi = units * shortest, units * longest + 150
            return lo - 26 <= n * CLOCK <= hi + 26

        rule(y, FIRST["low"], 127, lambda n: any(fits(n, k) for k in (1, 2, 3, 4)), "high", lambda n: y)
        rule(y, FIRST["one"], 15, lambda n: fits(n, 1), "low", lambda n: y)
        rule(y, FIRST["five"], 31, lambda n: fits(n, 5), "low", lambda n: y)
    return entry


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in NUMBERS.items()) + SOURCE)
    for sm, name in enumerate(("runs", "digits", "answer", "pause")):
        host.load_program(p[name], sm)
    rules = table(p["runs"])
    host.store_write(0, [rules[i] | rules[i + 1] << 8 for i in range(0, 2048, 2)])
    host.pio_compat(outputs=False, input_stage=True)    # IN sees a clock later what JMP PIN sees
    host.pin_match({0: 1})                              # and input 26 is the wire one more clock before

    runs = SMConfig.for_program(p["runs"]).set_in_pins(26).set_jmp_pin(0)
    runs.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    digits = SMConfig.for_program(p["digits"]).set_jmp_pin(0).set_in_shift(False, True, 9)
    digits.set_fifo_join("rx").set_host_width(16).set_status_irq(7)
    digits.set_watchdog_ticks(p["digits"].symbols["late"], GAP)
    answer = SMConfig.for_program(p["answer"]).set_set_pins(0, 1).set_clkdiv(2)
    answer.set_out_shift(False, False, 8).set_fifo_join("tx").set_host_width(8)
    pause = SMConfig.for_program(p["pause"]).set_in_pins(26).set_jmp_pin(0).set_status_irq(5)
    pause.set_in_shift(False, False, 32).set_watchdog_ticks(p["pause"].symbols["timeout"], IDLE)
    host.sm_init(0, runs)
    host.look_up(0, bytes=True)
    host.sm_init(1, digits)
    host.sm_init(2, answer)
    host.sm_init(3, pause)
    host.put(3, SEAL)
    host.sm_exec(3, isa.encode_pull())
    # Machine 3 starts 38 clocks before the wires have power, and must not count them as idle time.
    host.sm_exec(3, isa.encode_set(isa.SET_X, 0))
    host.sm_exec(3, isa.encode_jmp(0, p["pause"].symbols["begin"]) | BEGIN << 8)
    bus.write(R.INTE, 1 << 1)                           # the interrupt pin: machine 1 has a word
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def coded(x):
    c = (sum((a ^ x[0]) + j * a for j, a in enumerate(x)) + x[0]) % 256
    r = (len(x) + 1) // 2
    return x[:r] + [c] + x[r:]


def payload(data):
    """The payload of the coded bytes, or None if the number of bytes or the check is wrong."""
    n = len(data) - 1
    if not 1 <= n <= 32:
        return None
    r = (n + 1) // 2
    x = data[:r] + data[r + 1:]
    return x if coded(x) == data else None


def serve(desk):
    host, state, data = desk.host, [0, 0], []
    txf = R.sm_reg(2, R.SM_TXF)
    while True:
        desk.run(1)
        if not desk.interrupt():
            continue
        word = host.get(1)
        if word >= 256:         # a byte. Its pairs of bits were inverted by the last pair of the byte before
            data.append(word & 255 ^ 0x55 * (data[-1] & 3 if data else 0))
            continue
        if word:                # the message ended properly
            x = payload(data)
            if x is None:
                host.put(2, 0xFF)
            else:
                y = []
                for a in x:
                    state = [a, (state[1] + 1) % 256 if a == state[0] else 1]
                    y.append(a ^ state[1])
                y = coded(y)
                send = [len(y) - 1] + [b ^ 0x55 * (before & 3) for before, b in zip([0] + y, y)]
                host.bus.write_stream(txf, send[:8])        # the queue holds eight
                send = send[8:]
                while send:
                    room = 8 - host.tx_level(2)
                    if room:
                        host.bus.write_stream(txf, send[:room])
                        send = send[room:]
        data = []
