"""Silver Loom, the device. The chip deals with the wires, the processor with bytes.

Machine 0  judge   sees every change of the two wires, measures every run and looks it up in the store:
                   is this length legal for the unit U that the leader of this message has set?
Machine 1  digits  turns runs into groups and groups into bytes, checks the order of the masks
Machine 2  pause   finds 20 us of idle. During an answer it turns bytes into runs (two more pages of program)
Machine 3  answer  measures the delay after the request and makes every change of the answer

The processor gets: a byte, "a new message begins", "the message was right, and its bytes were whole" (pad 13),
"but something in it was far too long" (pad 14).
It gives: the bytes of the answer, how many groups they have, and which of four delays to take.

Clocks are at 48 MHz, 20.83 ns. Wire A is pad 0 and wire B pad 1. 1 is a released wire.
Input 26 is "both high", input 30 is "mask 1 of a request": A low and B high.
Flags: 4 "the leader was right" (0 to 1), 5 "the seal was right" (0 to 1), 6 "the chip answers" (3 to 2),
7 "20 us of idle" (2 to 0).
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

IDLE, HIGH, LOW = 0, 1, 2       # pages of machine 2

# MOV PC, PINS jumps to 12 + B A, the two wires (pads 2 and 3 are high, pad 4 is low), MOV PC, ~PINS to
# 16 + (not B) (not A), MOV PC, ::PINS to 2 * input 30. So the places 0, 2 and 12 to 19 are fixed.
JUDGE = """
.program judge
run2:                           ; a run of mask 2: look at both wires every other clock
    mov pc, ~pins
    nop                         ; never reached: 2 is a fixed place
run1:                           ; a run of mask 1, the same
    mov pc, pins
public good:                    ; the look-up says: a legal run. The next one is 11 clocks old
    jmp pin gap [1]
    mov pc, ::pins [8]
    nop                         ; never reached
public leader:                  ; the look-up says: a legal leader
    irq set 4
    out y, 3                    ; the class of U
gap:
    set x, 31 [8]
g1: jmp pin g2
    jmp len                     ; without the class: that is class 0
g2: jmp x-- g1
    jmp dead                    ; 12: mask 1 became mask 3
    jmp edge                    ; 13: mask 1 became mask 2
    jmp x-- run1                ; 14: still mask 1
    jmp edge                    ; 15: mask 1 became idle
    mov x, ~x                   ; 16: mask 2 became idle. Only a seal may do that: another part of the table
    jmp edge                    ; 17: mask 2 became mask 1
    jmp x-- run2                ; 18: still mask 2
.wrap_target
public dead:                    ; 19: mask 2 became mask 3
    irq clear 5
    wait 1 irq 7
    wait 0 gpio 26              ; the first fall
    set y, 0
    mov x, ~null
    jmp run1
edge:
    in y, 3
len:
    in x, 8                     ; the length, counted down
    push
    mov x, ~null [3]            ; the answer takes 4 clocks, or 5 when the processor uses the port
    pull
    out pc, 5
public seal:                    ; the look-up says: a legal seal
    irq set 5 [3]
.wrap
"""

# The TX queue holds one constant, 32 bits: for each low half l of a group the four numbers l^0, l^1, l^2, l^3.
# The first run drops l rows, the second q numbers, and what is then in front is the high half q^l.
# IN_BASE is wire B. MOV PC, PINS jumps to 6 + B, MOV PC, ~PINS to 25 - B (pads 2 and 3 are high, 4 and 5 low).
DIGITS = """
.program digits
k1: pull peek
    set y, 3 [15]
unit:
    set x, 14
a:  jmp pin a2                  ; still mask 1?
    jmp !osre second            ; that was the first run
    jmp !y fourth               ; that was the third, and it had 4 - l units
    jmp hold                    ; 6
.wrap_target
group:                          ; 7
    wait 0 gpio 26
    jmp pin k1
    wait 1 gpio 1               ; mask 2 after a gap: the seal
    wait 1 irq 5
    mov pins, ~isr              ; 1 if no byte is unfinished
public hold:                    ; the timeout leads here too
    wait 1 irq 4
    mov isr, ~null
    push                        ; a new message
.wrap
fourth:
    mov pc, pins                ; idle must follow the third run
second:
    mov pc, ~pins               ; and mask 2 the first
k3: in osr, 2                   ; h
    in pins, 1                  ; a 1 (wire B is high now), so that an unfinished byte shows
    out null, 32
    jmp unit [15]
a2: jmp x-- a
    out null, 8
    jmp y-- unit
    jmp hold                    ; 24
    in osr, 2 [15]              ; 25: l
b1: set x, 14
b:  jmp pin k3
    jmp x-- b
    out null, 2
    jmp !osre b1
    jmp hold                    ; much too long
"""

PAUSE = """
.program pause                  ; its pages never wrap: they end with a jump or a new page
again:
    set x, 1
    wait 1 gpio 26
    jmp w
public timeout:                 ; after 475 clocks of the same: idle, or not idle
    jmp pin quiet
    wait 1 gpio 26              ; no run and no group is that long (and the judge counts modulo 512 clocks)
    mov pins, x                 ; pad 14: this message is void
w:  wait 0 gpio 26
    mov x, status               ; was it the chip itself?
    jmp !x again
    irq clear 6
    set pins, HIGH
quiet:
    jmp x-- w                   ; twice 475 and a few
    jmp pin arm
    jmp again
arm:
    irq set 7
q:  jmp pin q
    mov pins, null              ; a message begins: take back both signs for the processor
    jmp again
public start:                   ; the machines start before the wires have power
    nop [31]
    jmp again [8]
"""

# One half of a byte, h1 h0 l1 l0, becomes the number of units less one of its three runs: l, h^l, 3-l.
# The word is LAST and seven zeros and the byte, twice. AT is where h1 is.
HALF = """
.program half
    pull peek
    out null, AT + 2
    out x, 2
    in x, 2
    out null, 12
    out x, 1                    ; h1
    out null, 1
    out y, 1                    ; l1
    jmp !y p1
    mov x, ~x
p1: in x, 1
    pull peek
    out null, AT + 1
    out x, 1                    ; h0
    out null, 1
    out y, 1                    ; l0
    jmp !y p2
    mov x, ~x
p2: in x, 1
    out null, 14
    out x, 2
    mov x, ~x
    in x, 2
    in null, 26                 ; this sends it to machine 3
"""
HALVES = {HIGH: HALF.replace("AT + 2", "10").replace("AT + 1", "9") + "    set pins, LOW\n",
          LOW: HALF.replace("AT + 2", "14").replace("AT + 1", "13") + """
    pull
    out x, 1
    jmp !x more
    set pins, IDLE
more:
    set pins, HIGH
"""}

ANSWER = """
.program answer                 ; mask 1 of an answer is wire B, mask 2 wire A
.wrap_target
again:
    wait 0 gpio 1
    wait 1 gpio 1
    jmp pin end                 ; idle after mask 2: that can be the end of the request
    jmp again
end:
    set x, 2 [5]
e:  jmp x-- e [31]
    jmp !osre go                ; the processor wants to answer
    jmp again
go: irq set 6
    out x, 5
    out y, 7
w:  jmp x-- w [28]              ; T: 1800 ns are three times 29 clocks
    set x, 8
    set pindirs, 2              ; the leader, 289 clocks: U = 668 or 669 ns
l:  jmp x-- l [31]
    set pindirs, 0 [31]         ; every run is k * 32 clocks and 1 or 2 more
group:
    out x, 2
    set pindirs, 2
r1: jmp x-- r1 [31]
    out x, 2
    set pindirs, 1
r2: jmp x-- r2 [31]
    out x, 2
    set pindirs, 2
r3: jmp x-- r3 [31]
    set pindirs, 0 [30]
    jmp y-- group
    set x, 11
    set pindirs, 1
s:  jmp x-- s [31]
    nop [1]
    set pindirs, 0
.wrap
"""

NS = 125 / 6                    # one clock
TURN = 22                       # clocks from the look that sees a change to the first look of the next run


def table(judge):
    """2048 bytes: what to do after a run, from the class of U (3 bits) and the length (8 bits). Class 0 is for the
    leader and for idle. A run of mask 2 that ends in idle is looked up with the length counted up.

    A look every other clock, and wires that are sampled: a count stands for a range of lengths. A run is
    right if any length in that range is legal for any U that the count of the leader allows."""
    where = judge.public
    entry = [where["dead"]] * 2048

    def meets(clocks, before, after, lo, hi):
        return (clocks - before) * NS < hi and (clocks + after) * NS > lo

    leaders = [j for j in range(256) if meets(5 + 2 * j, 2, 1, 5200, 5527)]
    first = (leaders[0] + leaders[-1]) // 2 - 3         # seven classes. The outer ones have two counts
    units = {}
    for j in leaders:
        lo, hi = max(5200, (3 + 2 * j) * NS), min(5527, (6 + 2 * j) * NS)
        c = min(max(j - first, 0), 6) + 1
        a, b = units.get(c, (9999, 0))
        units[c] = min(a, int(lo) // 8), max(b, int(hi) // 8)
        entry[255 - j] = where["leader"] | c << 5
    for c, (a, b) in units.items():
        for j in range(256):
            clocks = TURN + 2 * j
            for k in (1, 2, 3, 4):                      # masks 1 and 2 inside a group
                if meets(clocks, 2, 2, k * a, k * b + 150):
                    entry[c << 8 | 255 - j] = where["good"]
            if meets(clocks, 2, 2, max(7800, 12 * a), min(8430, 12 * b + 150)):
                assert entry[c << 8 | j] == where["dead"]
                entry[c << 8 | j] = where["seal"]
    for j in range(32):                                 # idle inside the message, the same for every U
        if meets(TURN - 1 + 2 * j, 2, 2, 650, 840):
            entry[31 - j] = where["good"]
    return entry


def paged(source):
    return assemble(".define IDLE %d\n.define HIGH %d\n.define LOW %d\n" % (IDLE, HIGH, LOW) + source)


def setup(desk):
    host, bus = desk.host, desk.host.bus
    judge, digits = assemble(JUDGE)["judge"], assemble(DIGITS)["digits"]
    pause, answer = paged(PAUSE)["pause"], assemble(ANSWER)["answer"]

    rules = table(judge)
    host.store_write(0, [rules[i] | rules[i + 1] << 8 for i in range(0, 2048, 2)])
    host.store_banks(host=1, pages=1)
    host.store_page(IDLE, pause)
    for page, source in HALVES.items():
        host.store_page(page, paged(source)["half"])
    for sm, program in enumerate((judge, digits, pause, answer)):
        host.load_program(program, sm)
    host.pin_match({0: 1, 1: 1})
    host.pin_match({0: 0, 1: 1}, second=True)

    c0 = SMConfig.for_program(judge).set_in_pins(0).set_jmp_pin(26)
    c0.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    c1 = SMConfig.for_program(digits).set_in_pins(1).set_jmp_pin(30).set_out_pins(13, 1)
    c1.set_in_shift(False, True, 10).set_out_shift(True, False, 32).set_tx_peek().set_host_width(32)
    c1.set_watchdog_ticks(digits.public["hold"], 410)
    c2 = SMConfig().set_jmp_pin(26).set_set_pins(27, 5)
    c2.set_in_shift(False, True, 32).set_out_shift(False, False, 32).set_tx_peek().set_host_width(16)
    c2.set_out_pins(14, 32).set_mov_status(False, 0).set_status_irq(6).set_watchdog_ticks(pause.public["timeout"], 475)
    c2.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    c3 = SMConfig.for_program(answer).set_jmp_pin(26).set_set_pins(0, 2)
    c3.set_out_shift(False, True, 6).set_fifo_join("tx").set_tx_link().set_host_width(16)

    host.sm_init(0, c0, judge.public["dead"])
    host.sm_init(1, c1, digits.public["hold"])
    host.put(1, sum((l ^ i) << 8 * l + 2 * i for l in range(4) for i in range(4)))
    c1.set_host_width(16)
    bus.write(R.sm_reg(1, R.SM_EXTCTRL), c1.extctrl)
    host.sm_init(2, c2, pause.public["start"])
    host.sm_init(3, c3)
    host.look_up(0, bytes=True)
    bus.write(R.INTE, 1 << 1)                       # the interrupt pin: machine 1 has a byte
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


# ---- bytes ----------------------------------------------------------------------------------------------
BEGIN = 0xFFFF


def byte(word):
    """The chip delivers the bits of a byte in this order: 32, 1, a one, 32, 1, a one (l, then h)."""
    l, h, m, n = word >> 8 & 3, word >> 6 & 3, word >> 3 & 3, word >> 1 & 3
    return h << 6 | l << 4 | n << 2 | m


def pack(x):
    r = (len(x) + 1) // 2
    c = (sum((a ^ x[j - 1]) * (j + 1) for j, a in enumerate(x)) + x[-1]) % 256
    return x[:r] + [c] + x[r:]


def unpack(coded):
    if not 2 <= len(coded) <= 33:
        return None
    r = len(coded) // 2                             # (n + 1) // 2 with n = len(coded) - 1
    x = coded[:r] + coded[r + 1:]
    return x if pack(x) == coded else None


def serve(desk):
    host, bus = desk.host, desk.host.bus
    bytes_to, start = R.sm_reg(2, R.SM_TXF), R.sm_reg(3, R.SM_TXF)
    s, got, was = [0, 1, 2, 3], [], 0
    while True:
        desk.run(1)
        right, was = desk.flag(13) and not was, desk.flag(13)
        if right:                                   # the message was right on the wires
            x = None if desk.flag(14) else unpack(got)
            if x is None:
                continue
            y = []
            for a in x:
                i, j = a % 4, (a >> 2) % 4
                s[i], s[j] = s[j], s[i]
                y.append((a & 240) + 4 * s[i] + s[j])
            send = pack(y)
            # which delay (T in steps of 600 ns), and the number of groups less one
            bus.write(start, 3 * (x[0] % 4) << 11 | (2 * len(send) - 1) << 4)
            send[-1] |= 0x8000                      # the last byte
            bus.write_stream(bytes_to, send[:4])
            for word in send[4:]:
                while not bus.poll() & 0x40:        # room in the queue of machine 2?
                    pass
                bus.write(bytes_to, word)
        elif desk.interrupt():
            word = host.get(1)
            if word == BEGIN:
                got = []
            else:
                got.append(byte(word))
