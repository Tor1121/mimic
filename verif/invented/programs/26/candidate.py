"""Program 26, Juniper: the chip as the device of the sheet.

Machine 0  judge   measures the leader, then every run against the leader's own unit
Machine 1  digits  turns wires and coarse lengths into bytes, says when a message ended properly
Machine 2  answer  page WATCH: no wire change without a pause; page SEND: the whole answer
Machine 3  pause   20 us of idle, and whether the message then starts on wire A

The processor gets whole bytes, "a new message" and "the message ended properly". It sorts
the bits of a byte, calculates, and gives back the bytes of the answer or a zero for silence.
All numbers of clocks are at 48 MHz. REPORT.md explains the windows.
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

WINDOW = 12         # clocks in which a run may end: 150 ns, what sampling adds, and the leader's rounding
PAUSE = 955         # an idle time of 958 clocks or more, as the chip sees it, is a pause (19.95 us)

# Input 26 is "both wires released", input 30 "both wires low". A wire that is pulled low reads 1.
# Flags: 3 "the leader was an odd number of clocks" (3 to 0), 4 "a message starts on A after a pause"
# (3 to 0), 5 "something was illegal" (0 and 2 to 1), 6 "a proper message has ended" (1 to 2),
# 7 "the leader has ended" (3 to 1).
SOURCE = """
.program judge              ; machine 0. JMP PIN is input 26. IN is flag 3. Y is the leader's length
dead:
    irq set 5
public idle:
    jmp pin idle            ; leaves one clock after the fall is seen
    set y, 8
    mov osr, y              ; the first step of the table: the gap after the leader
    wait 1 irq 4            ; no pause before it: the watchdog leads away, and machine 1 never starts
    set x, 28 [5]
a:  jmp pin dead [6]
    jmp x-- a
    jmp pin dead [1]        ; 248 clocks after the fall
c:  jmp pin run             ; 250, 252, ... 266
    jmp y-- c               ; too long: Y is 15 now, and for that the table allows nothing
.wrap_target
run:                        ; a run has just begun. OSR has the next step in its low five bits
    out isr, 5
public again:               ; the watchdog leads here: ISR has the step for "not yet ended"
    in y, 4
    in pins, 1
    push [4]                ; the store holds the rules
    pull
    out x, 3
    mov isr, x
    jmp !x high             ; only a pause between masks has no such step
    out x, 1
p:  jmp x-- p
    out x, 7
m:  jmp pin dead            ; low until its window opens
    jmp x-- m
    jmp pin dead
    wait 1 gpio 26          ; the window: WINDOW clocks, then the watchdog
    jmp run
high:
    out x, 8
h1: jmp x-- h1
    jmp pin h2              ; idle until its window opens
    jmp dead
h2: wait 0 gpio 26          ; the same window
.wrap

.program digits             ; machine 1. JMP PIN is input 26, IN is wire B
public start:               ; the watchdog leads here too: a message that broke off
    wait 1 irq 7
    mov isr, null
    push                    ; to the processor: a new message
fresh:
    set x, 1                ; a 1 above each byte
    mov isr, x
group:
    wait 0 gpio 26
    in pins, 1
    set y, 3 [18]
k:  set x, 14               ; ends up to 50, 82, 114 and 146 clocks after the fall are k = 1, 2, 3, 4
l:  jmp pin short
    jmp x-- l
    jmp y-- k
    mov x, isr              ; longer: only the end can be that long
    set y, 3                ; whole bytes, and it is on wire B
    wait 1 gpio 26 [19]     ; and time for the others to object
    jmp x!=y start
    mov x, status
    jmp !x good
    jmp start
good:
    irq set 6
    push                    ; to the processor: the message ended properly
    jmp start
short:
    in y, 2                 ; 4 - k
    wait 0 gpio 26
    in pins, 1
    wait 1 gpio 26
    push iffull
    mov x, isr
    jmp !x fresh
    jmp group

.program watch              ; machine 2, page 0. JMP PIN is input 30. X is the mask of a moment ago
top:
    mov y, status
    jmp !y look
    irq clear 6             ; a proper message has ended
    set x, 9
g:  jmp x-- g [7]           ; with the page change this is more than the 4000 ns of the sheet
    out y, 8                ; groups less one from the processor, or 0 for silence
    jmp !y top
    set pins, SEND
look:
    jmp pin bad             ; both wires are never low together
    mov isr, null
    in pins, 2
    mov y, isr
    jmp x!=y other
    jmp top
other:
    jmp !x fine
    jmp !y fine
bad:                        ; from one mask to another without a pause
    irq set 5
fine:
    mov x, y
    jmp top

.program send               ; machine 2, page 1. A run of k lasts 4 + 31 k clocks, U is 650
    set x, 2
    mov pindirs, x [31]     ; the leader, on B: 281 clocks
    set x, 6 [24]
a:  jmp x-- a [31]
    mov pindirs, null [31]
group:
    out x, 1                ; the first wire
    jmp !x b1
    jmp b2                  ; 1: mask 2 is A
b1: set x, 2                ; 0: mask 1 is B
b2: mov pindirs, x
    out x, 2                ; k - 1
    mov isr, ~null
    in x, 2
l1: jmp x-- l1 [30]
    mov pindirs, null [31]
    out x, 1                ; the second wire
    jmp !x c1
    jmp c2
c1: set x, 2
c2: mov pindirs, x
    mov x, ~isr [2]         ; 4 - k
l2: jmp x-- l2 [30]
    mov pindirs, null [31]
    jmp y-- group [30]
    set x, 1 [2]
    mov pindirs, x [31]     ; the end, on A: 378 clocks
    set x, 9 [25]
e:  jmp x-- e [31]
    mov pindirs, null
    set pins, WATCH

.program pause              ; machine 3. JMP PIN is input 26, IN is wires A and B
public start:               ; the machines start 38 clocks before the wires have power
    set x, 3 [7]
s:  jmp x-- s [7]
    jmp again
odd:
    irq set 3
even:
    irq set 7
idle:
    wait 0 gpio 26          ; the timeout leaves from here, and from a wire that is stuck low
again:
    wait 1 gpio 26
    jmp idle
public timeout:
    jmp pin quiet
    jmp again
quiet:
    jmp pin quiet
    irq clear 5
    irq clear 3
    mov isr, null
    in pins, 2
    mov x, isr
    set y, 1
    jmp x!=y again          ; not on A alone
    irq set 4 [1]
.wrap_target
    jmp pin even            ; 10, 12, ... clocks after the fall
    jmp pin odd
.wrap
"""

# Steps of the judge. 1 to 7 can follow when a window closes without an edge; 0 means "none".
SECOND, THIRD, FOURTH, NEAR_END, END, DEAD = 1, 2, 3, 4, 5, 7
GAP, BETWEEN, REST, AFTER, FIRST, DONE = 8, 9, 13, 17, 18, 19       # BETWEEN and REST: plus k - 1


def widths(n):
    """The shortest and the longest interval in ns that the chip can see as n clocks."""
    t = [k * 125 // 6 for k in range(n + 8)]
    return (min(t[j + n - 1] + 1 - t[j] for j in range(1, 7)), max(t[j + n] - t[j - 1] - 1 for j in range(1, 7)))


def window(k, leader):
    """The fewest and the most clocks a legal run k can be seen, if its leader was seen for `leader`."""
    shortest, longest = widths(leader)
    first = k * (max(5200, shortest) // 8)
    last = k * (min(5527, longest) // 8) + 150
    seen = [n for n in range(first * 6 // 125 - 1, last * 6 // 125 + 3)
            if widths(n)[1] >= first and widths(n)[0] <= last]
    return seen[0], seen[-1]


def rules():
    """The table of the judge, indexed by step * 32 + Y * 2 + flag 3. A word is, from bit 0:
    3 bits step after the window, 8 bits delay, 5 bits step after an edge."""
    def low(clocks, late, edge):            # from the clock of IN Y to the first clock of the window
        half, odd = divmod(clocks - 17, 2)
        assert 0 <= half < 128
        return late | odd << 3 | half << 4 | edge << 11

    def high(clocks, edge):
        assert 0 <= clocks - 14 < 256
        return clocks - 14 << 3 | edge << 11
    table = [low(17, DEAD, DEAD)] * 1024
    for leader in range(249, 267):
        odd = leader % 2
        at = {k: window(k, leader)[0] for k in (1, 2, 3, 4, 12)}
        put = {
            GAP: high(at[1] - 2 - odd, FIRST),
            FIRST: low(at[1] - 2, SECOND, BETWEEN),
            SECOND: low(at[2] - at[1] - WINDOW, THIRD, BETWEEN + 1),
            THIRD: low(at[3] - at[2] - WINDOW, FOURTH, BETWEEN + 2),
            FOURTH: low(at[4] - at[3] - WINDOW, NEAR_END, BETWEEN + 3),
            NEAR_END: low(at[12] - at[4] - WINDOW, DEAD, DONE),
            DONE: high(200, DEAD),
            AFTER: high(at[2] - 3, FIRST),
        }
        if window(12, leader)[1] - at[12] >= WINDOW:        # two lengths of the leader need a clock more
            put[NEAR_END] = low(at[12] - at[4] - 2 * WINDOW, END, DEAD)     # an edge here is too early
            put[END] = high(14, DEAD)                                       # 13 clocks later: idle?
        for k in (1, 2, 3, 4):
            put[BETWEEN + k - 1] = high(at[1] - 3, REST + 4 - k)            # the second wire has 5 - k
            put[REST + k - 1] = low(at[k] - 2, DEAD, AFTER)
        for step, word in put.items():
            table[step << 5 | (266 - leader) // 2 << 1 | odd] = word
    return table


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble(".define WATCH 0\n.define SEND 1\n" + SOURCE)
    host.store_write(0, rules())
    host.store_banks(host=1, pages=1)
    host.store_page(0, p["watch"])
    host.store_page(1, p["send"])
    for sm, name in enumerate(("judge", "digits", "watch", "pause")):
        host.load_program(p[name], sm)
    bus.write(R.PAD_IN_INV, 3)
    host.pin_match({0: 0, 1: 0})
    host.pin_match({0: 1, 1: 1}, second=True)

    judge = SMConfig.for_program(p["judge"]).set_jmp_pin(26).set_in_pins(19)
    judge.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    judge.set_watchdog_ticks(p["judge"].public["again"], WINDOW)
    digits = SMConfig().set_jmp_pin(26).set_in_pins(1).set_in_shift(False, False, 8).set_fifo_join("rx")
    digits.set_mov_status(False, 0).set_status_irq(5).set_host_width(16)
    digits.set_watchdog_ticks(p["digits"].public["start"], 500)
    answer = SMConfig().set_jmp_pin(30).set_in_pins(0).set_out_pins(0, 2).set_set_pins(27, 5)
    answer.set_in_shift(False, False, 32).set_out_shift(False, True, 8).set_fifo_join("tx")
    answer.set_mov_status(False, 0).set_status_irq(6).set_host_width(8)
    answer.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    pause = SMConfig.for_program(p["pause"]).set_jmp_pin(26).set_in_pins(0).set_in_shift(False, False, 32)
    pause.set_watchdog_ticks(p["pause"].public["timeout"], PAUSE)
    host.sm_init(0, judge, p["judge"].public["idle"])
    host.sm_init(1, digits, p["digits"].public["start"])
    host.sm_init(2, answer)
    host.sm_init(3, pause, p["pause"].public["start"])
    host.look_up(0)
    bus.write(R.INTE, 1 << 1)                               # the interrupt pin: a word from machine 1
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


# ---- the processor: bytes only ----------------------------------------------------------------

def nibble_in(g):           # first wire, two inverted bits, second wire: to the value of the group
    return (~g & 6) << 1 | (g & 1) << 1 | g >> 3


def nibble_out(v):          # the value to first wire, high bits, second wire
    return (v & 1) << 3 | (v >> 2) << 1 | v >> 1 & 1


FROM_WIRE = [nibble_in(b >> 4) << 4 | nibble_in(b & 15) for b in range(256)]
TO_WIRE = [nibble_out(b >> 4) << 4 | nibble_out(b & 15) for b in range(256)]


def check(x):
    return sum((j + 1) * (a ^ a >> 1) for j, a in enumerate(x)) % 256


def operate(s, x):
    s, y = list(s), []
    for a in x:
        s[a % 4] = min(255, s[a % 4] + a // 4)
        y.append(s[a % 4] ^ a)
    return y, [v // 2 for v in s]


def serve(desk):
    bus = desk.host.bus
    rx, tx = R.sm_reg(1, R.SM_RXF), R.sm_reg(2, R.SM_TXF)
    state, coded = [0, 0, 0, 0], []
    while True:
        if not desk.interrupt():
            desk.run(1)
            continue
        word = bus.read(rx)
        if word == 0:                                       # a new message
            coded = []
        elif word >= 256:
            coded.append(FROM_WIRE[word & 255])
        elif not 2 <= len(coded) <= 33 or check(coded[1:]) != coded[0]:
            bus.write_stream(tx, [0])
        else:                                               # it ended properly
            y, state = operate(state, coded[1:])
            send = [2 * len(coded) - 1] + [TO_WIRE[b] for b in [check(y)] + y]
            bus.write_stream(tx, send[:8])
            for b in send[8:]:
                while not bus.poll() & 0x40:                # room in the queue of machine 2?
                    pass
                bus.write_stream(tx, [b])
