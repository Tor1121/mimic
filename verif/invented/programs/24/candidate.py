"""Rust Finch, the device. The chip judges every run, turns the runs into bytes and sends the
answer. The processor sees bytes and two signs of the chip, and calculates.

Machine 0  judge    measures every run, holds it and the new mask against tables in the store,
                    page 1 measures the seal and gives the verdict on pads 12 and 13
Machine 1  bytes    turns the masks of a group into four bits and queues whole bytes
Machine 2  watch    tells the judge when "all low" begins and ends. Its page 3 sends the answer
Machine 3  pause    finds 20 us of idle and tells the judge when idle begins and ends

A wire that is pulled low reads as 1 (PAD_IN_INV). All numbers of clocks are at 48 MHz.
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

# Flags. EDGE is up for two clocks when idle or "all low" begins or ends, BEAT comes 22 clocks
# after it. TURN: a good message has ended. QUIET is up from 20 us of idle to the next fall.
# ODD: a mask changed inside a run.
NAMES = dict(EDGE=0, TURN=1, BEAT=2, QUIET=4, ODD=5, P_QUIET=20, P_IDLE=30, P_ALL=26,
             RUNS=0, SEAL=1, WATCH=2, SEND=3)

SOURCE = """
.program runs               ; machine 0, page 0. OSR is the state, Y the unit measured on the leader
    wait 1 gpio P_QUIET
    wait 0 gpio P_QUIET     ; a frame begins
    mov pins, null          ; the last verdict is over
    set y, 4
    mov x, ~null
    irq clear BEAT
lead:
    jmp pin led
    jmp x-- lead
public gone:                ; at 8: the low three bits are 0, see tables()
    set pins, SEAL
.wrap_target
public next_run:
    wait 1 irq BEAT         ; from here the count of a run starts at a fixed distance from its edge
    set x, 31
r1: jmp pin over
    jmp x-- r1
    set pins, SEAL          ; longer than any run but the seal
over:
    in y, 5                 ; 1. was the run one unit long, or two?
    in x, 5
    mov x, osr
    push
    pull
    in osr, 3               ; 2. may it come here, and may this mask follow?
    in x, 4
    in pins, 4
    push
    pull
    out pc, 4               ; next_run or gone. The new state stays in OSR
led:
    jmp pin even            ; the flag is up for two clocks: this tells which of the two it was
    set y, 5
even:
    in y, 3
    in x, 8
    push
    pull
    out y, 5                ; the unit, and state 1
.wrap

.program seal               ; machine 0, page 1
    mov x, osr
    jmp !x maybe            ; state 0: whole bytes, and now D is low
dead:
    set x, 1
    mov pins, x             ; to the processor: this message was damaged
    set pins, RUNS
maybe:
    mov x, y [31]
fine:
    jmp x-- fine
    mov isr, ~null [5]
look:                       ; no wire but D, looked at every twelfth clock
    mov osr, pins
    out x, 3
    jmp x-- dead
    in null, 3
    mov x, isr
    jmp x-- look [6]
    mov osr, pins
    out x, 3
    jmp x-- dead
    out null, 15
    out x, 1                ; BEAT: there was an edge already
    jmp x-- dead
    set x, 5
last:
    jmp pin end
    jmp x-- last
    jmp dead
end:
    mov osr, pins [1]
    out x, 4
    jmp x-- dead            ; not idle
    mov x, status
    jmp x-- dead            ; ODD
    mov pins, ~null         ; to the processor: the message ended properly
    irq set TURN
    set pins, RUNS

.program bytes              ; machine 1, JMP PIN is "idle". The timeout leads to start
.wrap_target
public start:
    mov x, status
    jmp !x start            ; until 20 us of idle
s2: mov x, status
    jmp x-- s2              ; until a frame begins
    mov isr, null
    set y, 31
lead:                       ; only A may be low, and not for more than 416 clocks
    mov osr, pins [8]
    out x, 3
    jmp x-- start
    jmp pin group
    jmp y-- lead
    jmp start
group:
    wait 0 gpio P_IDLE
    mov osr, pins           ; one wire is low. D comes first
    set y, 3 [19]
    irq set BEAT            ; for machine 3, which must not take its eyes off the wires now
f1: out x, 1
    jmp x-- g1
    jmp y-- f1
g1: in y, 2
    wait 1 gpio P_ALL
    wait 0 gpio P_ALL
    mov osr, ~pins          ; one wire is high
    set y, 3
f2: out x, 1
    jmp x-- g2
    jmp y-- f2
g2: in y, 2                 ; the fourth pair of bits sends the byte
    wait 1 gpio P_IDLE
    jmp group
.wrap

.program watch              ; machine 2, page 2, JMP PIN is TURN. The timeout leads to 0
.wrap_target
public z:
    jmp pin turn
    mov x, status
    jmp !x z                ; until 20 us of idle
z2: mov x, status
    jmp x-- z2              ; until a frame begins
again:
    wait 1 gpio P_ALL
    irq set EDGE [1]
    irq clear EDGE [18]
    irq set BEAT
    wait 0 gpio P_ALL
    irq set EDGE [1]
    irq clear EDGE
    mov isr, null
    in pins, 4
    mov y, isr [15]
    irq set BEAT
    jmp !y again
same:                       ; the mask may only change to idle
    mov isr, null
    in pins, 4
    mov x, isr
    jmp x!=y other
    jmp same
other:
    jmp !x again
    irq set ODD
    jmp again
turn:
    irq clear TURN [31]
    nop [31]
    set y, 0
    out x, 8                ; from the processor: 1 answer, 0 silence
    jmp !x z
    set pins, SEND
.wrap

.program send               ; machine 2, page 3
    set x, 2                ; B is mask 1 of the answer
    mov pindirs, x [31]
    set x, 7 [5]
ld: jmp x-- ld [30]
idle:
    mov pindirs, null [16]
    jmp !osre digit [9]
    set x, 1 [7]            ; no more bytes: the seal, A
    mov pindirs, x [31]
    set x, 9 [31]
sl: jmp x-- sl [31]
    mov pindirs, null
    set pins, WATCH
first:
    mov pindirs, isr [31]   ; one wire
    mov y, isr [2]
    mov pindirs, ~null [24] ; all wires
digit:                      ; two bits: 17 shifted right by three minus their number
    set x, 17
    mov isr, x
    out x, 1
    jmp x-- d1
    in null, 1
d1: out x, 1
    jmp x-- d2
    in null, 2
d2: jmp !y first
    mov x, isr
    jmp x!=y m3
    nop [31]                ; the same number again: all wires for two units
m3: mov pindirs, ~isr [31]  ; all wires but one
    set y, 0 [1]
    jmp idle

.program pause              ; machine 3, JMP PIN is "idle". The timeout leads to late
.wrap_target
again:
    wait 1 gpio P_IDLE
idle:
    irq set EDGE [1]
    irq clear EDGE [18]
    irq set BEAT
    wait 0 gpio P_IDLE      ; the timeout leaves from here
    irq set EDGE [1]
    irq clear EDGE
    mov osr, pins
    out y, 4
    mov isr, ~null
same:                       ; for 288 clocks the mask may only change to idle or "all low", and
    jmp pin idle            ; it looks for idle every third clock, so that the pause is measured well
    mov osr, pins
    out x, 4
    jmp pin idle
    jmp x!=y other
    in null, 1
    jmp pin idle
    mov x, isr
    jmp x-- same
    jmp again               ; this is the seal, and its end must be seen at once
other:
    set y, 15
    jmp x!=y odd
    jmp again
public late:
    jmp pin quiet
    jmp again
quiet:
    irq set QUIET
q1: jmp pin q1
    irq clear ODD [1]       ; QUIET must be up for three clocks, or machine 2 may miss it
    irq clear QUIET
    jmp again
odd:
    irq set ODD
.wrap
"""

T = 125 / 6                         # ns
# Measured on the model. A run of N clocks (from the clock that sees one edge to the clock that
# sees the next) leaves the loop at count i when N is RUN + 2 * i or one less, the leader at
# count i with LEAD + 2 * i, less one if "odd".
RUN, LEAD = 23, 7
PAUSE = 933                         # ticks of the watchdog that finds 20 us of idle
GONE, NEXT_RUN = 8, 9               # addresses in the program runs


def fits(lo, hi):
    """The numbers of clocks that a duration of lo to hi ns can show."""
    return range(int(lo / T), -int(-hi // T) + 1)


def units():
    """For each length of the leader in clocks: the code, and the units it may mean. The code
    also says how long the seal must last at least, 12 units, in clocks."""
    result = {}
    for n in fits(5200, 5527):
        us = {ns // 8 for ns in range(5200, 5528) if (n - 1) * T < ns < (n + 1) * T}
        result[n] = 8 + int(12 * min(us) / T) - int(12 * 650 / T), us
    return result


# The state of machine 0: which run is on the wires, and whether the byte has four bits already.
# "one" also stands for the "all low" after it, which is why it knows its number. State 0 is the
# only one in which a seal can begin.
STATES = [("one", 3, 0), ("idle", 0), ("idle", 1), ("three", 0), ("three", 1)]
STATES += [("one", i, half) for half in (0, 1) for i in range(4) if (i, half) != (3, 0)]


def follow(state, k, mask):
    """The state after a run of k units in this state, when the next mask is this one. Or None."""
    kind, half = state[0], state[-1]
    if kind == "idle" and k == 1 and mask in (1, 2, 4, 8):
        return "one", (1, 2, 4, 8).index(mask), half
    if kind == "one" and k == 1 and mask == 15:
        return state
    if kind == "one" and 15 ^ mask in (1, 2, 4, 8):
        return ("three", half) if (15 ^ mask == 1 << state[1]) == (k == 2) else None
    if kind == "three" and k == 1 and mask == 0:
        return "idle", 1 - half
    return None


def tables():
    """2,048 bytes for machine 0.

    0 yyyyy ccccc       length of a run: 6 one unit, 7 two units, 0 neither (y the unit, c the count)
    1 0 p cccccccc      leader: the unit's code in bits 4..0, the first state above it
    1 1 k ssss mmmm     one or two units long (k = 0, 1) in state s, then mask m: the address to go
                        on at, and the new state above it
    0 00 ssss mmmm      neither: gone. So no unit has a code below 8, and a leader that is not
                        legal gets code 0.
    """
    gone, start = 0xF0 | GONE, STATES.index(("idle", 0)) << 5
    table = [gone] * 256 + [0] * 768 + [start] * 512 + [gone] * 512
    lead = units()
    for code, us in lead.values():
        for k in (1, 2):
            legal = {n for u in us for n in fits(k * u, k * u + 150)}
            for i in range(32):
                if legal & {RUN + 2 * i, RUN + 2 * i - 1}:
                    table[code << 5 | 31 - i] = 5 + k
    for odd in (0, 1):
        for i in range(256):
            n = LEAD + 2 * i - odd
            if n in lead:
                table[(4 | odd) << 8 | 255 - i] = start | lead[n][0]
    for s, state in enumerate(STATES):
        for k in (1, 2):
            for mask in range(16):
                after = follow(state, k, mask)
                if after:
                    table[(5 + k) << 8 | s << 4 | mask] = STATES.index(after) << 4 | NEXT_RUN
    return table


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    assert (p["runs"].public["gone"], p["runs"].public["next_run"]) == (GONE, NEXT_RUN)
    rules = tables()
    host.store_write(0, [rules[i] | rules[i + 1] << 8 for i in range(0, 2048, 2)])
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(("runs", "seal", "watch", "send")):
        host.store_page(page, p[name])
    for sm, name in enumerate(("runs", "bytes", "watch", "pause")):
        host.load_program(p[name], sm)
    bus.write(R.PAD_IN_INV, 0xF)
    host.pin_match({w: 1 for w in range(4)})                # input 26: all low
    host.pin_match({w: 0 for w in range(4)}, second=True)   # input 30: idle

    judge = SMConfig.for_program(p["runs"]).set_in_pins(0).set_jmp_pin(16 + NAMES["EDGE"])
    judge.set_out_pins(12, 2).set_set_pins(27, 5).set_status_irq(NAMES["ODD"])
    judge.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    data = SMConfig.for_program(p["bytes"]).set_in_pins(4).set_jmp_pin(NAMES["P_IDLE"])
    data.set_in_shift(True, True, 8).set_out_shift(False, False, 32).set_fifo_join("rx")
    data.set_host_width(8, rx_top=True).set_status_irq(NAMES["QUIET"])
    data.set_watchdog_ticks(p["bytes"].public["start"], 100)
    send = SMConfig.for_program(p["watch"]).set_in_pins(0).set_jmp_pin(16 + NAMES["TURN"])
    send.set_wrap(0, 31).set_out_pins(0, 4).set_set_pins(27, 5).set_status_irq(NAMES["QUIET"])
    send.set_in_shift(True, False, 32).set_out_shift(True, True, 8).set_fifo_join("tx").set_host_width(8)
    send.set_watchdog_ticks(p["watch"].public["z"], 380)
    for c in (judge, send):
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    pause = SMConfig.for_program(p["pause"]).set_in_pins(0).set_jmp_pin(NAMES["P_IDLE"])
    pause.set_in_shift(False, False, 32).set_out_shift(True, False, 32).set_watchdog_ticks(p["pause"].public["late"], PAUSE)
    for sm, config in enumerate((judge, data, send, pause)):
        host.sm_init(sm, config)
    host.look_up(0, bytes=True)
    bus.write(R.INTE, 1 << 1)                               # the interrupt pin: machine 1 has a byte
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def packed(x):
    c = (sum((a + 1) * (a + 3 * j) for j, a in enumerate(x)) ^ len(x)) % 256
    return x[::2] + [c] + x[1::2]


def unpacked(coded):
    """The payload, or None."""
    n = len(coded) - 1
    if not 1 <= n <= 32:
        return None
    x = [0] * n
    x[::2], x[1::2] = coded[:(n + 1) // 2], coded[(n + 1) // 2 + 1:]
    return x if packed(x) == coded else None


def operate(s, x):
    y = []
    for a in x:
        j = a & 3
        if a & 128:
            s[j] = a >> 2 & 31
        y.append(s[j] ^ a)
    return y


def serve(desk):
    host, s, coded, open_turn = desk.host, [1, 3, 5, 7], [], True
    txf = R.sm_reg(2, R.SM_TXF)
    while True:
        desk.run(1)
        if desk.interrupt():                                # a byte is waiting
            coded.append(host.get(1))
            continue
        good, bad = desk.flag(13), desk.flag(12) and not desk.flag(13)
        if bad:                                             # damaged: forget it
            coded = []
        elif not good:
            open_turn = True
        elif open_turn:                                     # the message ended properly
            open_turn, x, coded = False, unpacked(coded), []
            if x is None:
                host.put(2, 0)
                continue
            send = [1] + packed(operate(s, x))
            host.bus.write_stream(txf, send[:8])
            send = send[8:]
            while send:
                room = 8 - host.tx_level(2)
                if room:
                    host.bus.write_stream(txf, send[:room])
                    send = send[room:]
