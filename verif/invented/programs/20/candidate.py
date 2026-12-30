"""Rain Barrel, the device. The chip judges every mask and every time, turns pulses into
bytes and sends the answer. The processor sees whole bytes and two signs, "a message begins"
and "the message ended properly", and calculates.

Machine 0  frame    20 us of idle, the leader, and which pulse of its byte each pulse is
Machine 1  judge    is every run 650 to 800 (or a gap 1300 to 1450, or the seal 7800 to 7950) ns long?
Machine 2  value    two lanes and a tail make 4 bits, two groups make a byte, the byte goes to the processor
Machine 3  watch    while a request comes: is exactly one wire low, and the same one for the whole pulse?
           send     after a valid end: the answer, byte by byte from the store

A chip clock is 20.83 ns. "Pulse" means that a wire is low, "gap" that all are high.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

SOURCE = """
.define IDLE   26           ; input: the wires A, B and C are all high (PIN_MATCH)
.define JUDGE  0            ; flags. 0 to 1: the leader was long enough
.define PULSE  1            ; 0 to 2: a pulse begins
.define VALUE  2            ; 0 to 2: as JUDGE
.define INSIDE 4            ; 0 to 1: this pulse is not the first one of a byte
.define GOOD   5            ; 1 to 0, 2 and 3: a valid request has ended. For 110 clocks
.define LONG   6            ; 1 to 2: this gap is a long one
.define BAD    7            ; 0, 2 and 3 to 1: something is wrong in this message

.program frame              ; machine 0. JMP PIN is IDLE
public start:               ; the machines start a little before the wires have power
    set x, 8 [31]
s:  jmp x-- s
    jmp again
public quiet:               ; the timeout of both waits below
    jmp pin armed
    jmp again               ; a wire is stuck low
armed:
    jmp pin armed           ; as long as it lasts
    irq clear BAD
    irq clear LONG
    irq clear PULSE
    mov osr, ~pins          ; B and C, 1 is low
    out x, 2
    jmp x-- again           ; the leader is A alone
    mov x, isr [1]          ; ISR is always 118. Look every 2 clocks: if this is all, the idle time begins here
l:  jmp pin again           ; still low after 245, or it is shorter than 5200
    jmp x-- l
    irq set JUDGE
    irq set VALUE
    set y, 0
    set x, 3
u:  jmp pin again           ; to 257: the leader ends in time
    jmp x-- u
    irq set BAD             ; longer than 5350
again:
.wrap_target
    wait 1 gpio IDLE
    wait 0 gpio IDLE
    mov x, status           ; GOOD? Then the message is closed, and whatever follows is not passed on
    jmp x-- again
    jmp y-- inside
    irq clear INSIDE
    set y, 3
    jmp tell
inside:
    irq set INSIDE
tell:
    irq set PULSE
.wrap

.program judge              ; machine 1. JMP PIN is IDLE. X is 0 where a timeout means "wrong"
start:
    set x, 0
ready:
    wait 1 irq JUDGE        ; out of it 1 clock late if the timeout is just then
    wait 1 gpio IDLE        ; the end of the leader
.wrap_target
    set x, 13 [1]           ; a gap: still high after 29 clocks
g1: jmp pin g2
    jmp start
g2: jmp x-- g1
    wait 0 gpio IDLE        ; and no longer after 40
pulse:
    set x, 13 [1]           ; a pulse: the same, or one clock later after a long gap
p1: jmp pin start
    jmp x-- p1
    wait 1 gpio IDLE
.wrap
long:                       ; 41 clocks high: a long gap?
    irq set LONG
    set x, 7                ; still high after 59
h1: jmp pin h2
    jmp start
h2: jmp x-- h1
    set x, 0
    wait 0 gpio IDLE        ; and no longer after 71
    jmp pulse
public late:
    jmp !x ready
    jmp pin long
    set x, 0                ; low for longer than a pulse: only the seal is
    wait 0 gpio 2           ; it is on C ("watch" says that no other wire is low, from its first to its last clock)
    mov x, osr [1]          ; OSR is always 162
s1: jmp pin start           ; still low after 371
    jmp x-- s1
    set x, 0
    wait 1 gpio IDLE        ; and no longer after 383
    wait 0 irq INSIDE       ; the bytes are whole
    wait 0 irq BAD
    irq set GOOD            ; the last of the 32 words. The first one follows

.program value              ; machine 2. JMP PIN is LONG. IN base is wire B
wrong:
    irq set BAD
reset:
    set y, 0
    wait 1 irq VALUE
    mov isr, ~null          ; with the first pulse this becomes the word 00FF: a message begins
    in null, 4
.wrap_target
    wait 1 irq PULSE        ; the first pulse of a group
    mov osr, ~pins          ; the lane: 0 is A, 1 is B, 2 is C
    jmp pin nine
put:
    in y, 4                 ; the group before: Y is 15 - v
    out x, 2
    set y, 19               ; to 15 - lane
a1: jmp y-- a2
a2: jmp x-- a1
    wait 1 irq PULSE        ; the second pulse
    jmp pin wrong           ; no long gap inside a group
    mov osr, ~pins
    out x, 2
b1: jmp y-- b2              ; less 3 * lane
b2: jmp y-- b3
b3: jmp y-- b4
b4: jmp x-- b1
.wrap
nine:                       ; the gap was long: less 9
    irq clear LONG
    set x, 8
n1: jmp y-- n2
    jmp wrong               ; more than 15 (or a long gap after the leader)
n2: jmp x-- n1
    jmp put
public late:                ; no pulse for 380 clocks: after a seal its end has just been judged
    mov x, status           ; GOOD?
    jmp !x reset
    mov isr, ~null          ; the word FFFF: the message ended properly
    push noblock
    jmp reset

.program watch              ; machine 3, page 0. JMP PIN is IDLE
look:
    mov x, status           ; GOOD?
    jmp !x wires
    set x, 27               ; a valid request has ended. No answer before 4000
d:  jmp x-- d [3]
    irq clear GOOD
    pull block              ; the processor: all ones to answer, 0 for silence
    out y, 9                ; 511: ~Y is the address of the first byte of the answer
    jmp !y look
    set pins, SEND
wires:
    jmp pin look
    mov isr, null
    in pins, 3
    mov y, isr              ; the levels of C, B and A
    set x, 6
    jmp x!=y c1
    jmp same
c1: set x, 5
    jmp x!=y c2
    jmp same
c2: set x, 3
    jmp x!=y bad            ; not one wire alone
same:
    mov isr, null
    in pins, 3
    mov x, isr
    jmp x!=y other
    jmp same
other:
    jmp pin look
bad:
    irq set BAD
    jmp look

.program send               ; machine 3, page 1
    set x, 4                ; the leader: C for 5850 to 6000, 281 to 288 clocks
    mov pindirs, x
    set x, 8 [30]
l:  jmp x-- l [27]
    mov pindirs, null [21]
byte:
    mov isr, ~y             ; the next address
    push
    pull                    ; the byte, plus 256 if it is the last one
    mov isr, osr
    push
    pull                    ; its lanes and tails
    jmp y-- group
group:
    out pindirs, 3 [32 - 1]
    mov pindirs, null [31]
    out pindirs, 3 [31]
    mov pindirs, null [14]
    out x, 1
    jmp !x short
    nop [30]                ; a long gap has 31 clocks more
short:
    jmp !osre second
    out x, 1
    jmp !x byte [1]
    set x, 1 [13]
    mov pindirs, x          ; the seal: A for 7800 to 7950, 375 to 381 clocks
    set x, 11 [3]
e:  jmp x-- e [30]
    mov pindirs, null
    set pins, WATCH
second:
    jmp group [16]
"""
WATCH, SEND = 0, 1          # pages, in the upper half of the store
ANSWER = 512                # the bytes of the answer, in the lower half after the table
NUMBERS = dict(WATCH=WATCH, SEND=SEND)
QUIET, LATE, SILENCE = 955, 10, 380     # clocks of the three watchdogs


def table():
    """For each byte (and again, with bit 14, for the last one of an answer) the wires to pull low."""
    def group(v):
        lane = lambda d: 4 >> d         # answers use the pins C, B, A
        return lane(v % 3) | lane(v // 3 % 3) << 3 | v // 9 << 6
    once = [group(b & 15) | group(b >> 4) << 7 for b in range(256)]
    return once + [w | 1 << 14 for w in once]


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in NUMBERS.items()) + SOURCE)
    host.store_write(0, table())
    host.store_banks(host=1, pages=1)
    host.store_page(WATCH, p["watch"])
    host.store_page(SEND, p["send"])
    host.store_banks(pages=1)
    bus.write(R.STORE_PTR, ANSWER)
    host.pin_match({0: 1, 1: 1, 2: 1})
    for sm, name in enumerate(("frame", "judge", "value", "watch")):
        host.load_program(p[name], sm)

    frame = SMConfig.for_program(p["frame"]).set_jmp_pin(26).set_in_pins(1).set_out_shift(True, False, 32)
    frame.set_mov_status(False, 0).set_status_irq(5)
    frame.set_watchdog_ticks(p["frame"].public["quiet"], QUIET)
    judge = SMConfig.for_program(p["judge"]).set_jmp_pin(26)
    judge.set_watchdog_ticks(p["judge"].public["late"], LATE)
    value = SMConfig.for_program(p["value"]).set_jmp_pin(16 + 6).set_in_pins(1).set_out_shift(True, False, 32)
    value.set_in_shift(True, True, 8).set_fifo_join("rx").set_host_width(16, rx_top=True)
    value.set_mov_status(False, 0).set_status_irq(5).set_watchdog_ticks(p["value"].public["late"], SILENCE)
    watch = SMConfig.for_program(p["watch"]).set_jmp_pin(26).set_in_pins(0)
    watch.set_wrap(0, 31)                           # both pages: neither runs past its last word
    watch.set_in_shift(False, False, 32).set_out_shift(True, False, 8).set_out_pins(0, 3).set_set_pins(27, 5)
    watch.set_mov_status(False, 0).set_status_irq(5).set_host_width(8)
    watch.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(0, frame, p["frame"].public["start"])
    host.sm_init(1, judge)
    for sm, count in ((0, 118), (1, 162)):          # two loops are longer than SET can say
        host.put(sm, count)
        host.sm_exec(sm, isa.encode_pull())
    host.sm_exec(0, isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_OSR))
    host.sm_init(2, value)
    host.sm_init(3, watch)
    host.look_up(3)
    bus.write(R.INTE, 1 << 2)                       # the interrupt pin: a word from machine 2 is waiting
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def coded(x):
    c = (max(x) ^ min(x) ^ sum((j + 7) * a for j, a in enumerate(x))) % 256
    return x[::2] + [c] + x[1::2]


def payload(data):
    """The bytes of a request, or None."""
    n = len(data) - 1
    if not 1 <= n <= 32:
        return None
    x = [0] * n
    x[::2], x[1::2] = data[:(n + 1) // 2], data[(n + 1) // 2 + 1:]
    return x if coded(x) == data else None


def serve(desk):
    host, bus = desk.host, desk.host.bus
    s, data = [0] * 5, []
    while True:
        if not desk.interrupt():
            desk.run(4)
            continue
        word = host.get(2)
        if word == 0x00FF:                          # a message begins
            data = []
        elif word != 0xFFFF:
            data.append(word >> 8 ^ 255)            # the chip sends the bits inverted
        else:                                       # it ended properly
            x, data = payload(data), []
            if x is None:
                host.put(3, 0)
                continue
            host.put(3, 255)                        # answer. The bytes follow while the leader is on the wire
            y = []
            for a in x:
                j = a % 5
                s[j] = (s[j] + 1 + a // 5) % 256
                y.append(s[j])
            s = s[1:] + s[:1]
            answer = coded(y)
            answer[-1] |= 256
            bus.write_stream(R.STORE_DATA, answer)
            bus.write(R.STORE_PTR, ANSWER)
