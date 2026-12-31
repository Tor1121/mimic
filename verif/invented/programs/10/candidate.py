"""Driftwood, number 10. The chip is the device.

The chip measures every run of a request, checks the order of the lanes, packs the groups
into bytes, finds the start, the end and the pause, and makes every edge of the answer.
The processor gets bytes and signs, checks the sum and calculates the answer.

Machine 0  change   reports every change of the two wires, on a grid of two clocks
Machine 1  meter    measures each run between two reports
Machine 2  lanes    checks the lanes and packs bytes; its second page sends the answer
Machine 3  pause    50 us of idle, and the first fall after it

A clock is 20.83 ns. Inside the chip a 1 is a wire pulled low, so the pads 1 and 0 (B and A)
read as the mask of a request. IRQ flags: 4 "a message begins" (3 to 0), 5 "start again" (1 to 0).
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = False

SOURCE = """
.program change             ; machine 0. Y is what the pins showed last
again:
    irq clear 5
public idle:
    wait 1 irq 4            ; the first fall after a pause
    mov y, pins
    mov osr, y
    out x, 1
    jmp !x idle             ; the leader is A alone
    out x, 1
    jmp !x leader
    jmp idle
leader:
    set x, 1                ; the word 1: a message begins
    mov isr, x
    push noblock
.wrap_target
look:
    mov x, pins
    jmp x!=y other
.wrap
other:
    jmp pin again           ; flag 5: the meter has given up, or the message is over
    mov y, pins             ; again, because input 26 follows the wires a clock later
    mov isr, y              ; its low three bits: 1 (wire C is always high), B, A
    push noblock
    jmp look [1]            ; eight clocks for a report: the grid stays

.program meter              ; machine 1. Y is 3 in the leader and in an exit lane, then 2 idle, 1 entry, 0 overlap
dead:
    irq wait 5              ; until machine 0 has stopped
public start:
    out x, 3
    set y, 1
    jmp x!=y start
    mov isr, x
    in null, 9              ; with the end of the leader this is the word 0x1004
    set x, 19 [5]
l:  jmp x-- l [19]
    set y, 3
    jmp window
next_run:
    out x, 3
    in x, 3                 ; four runs are a group, and a word
    jmp y-- unit
    set y, 3 [31]           ; the exit lane takes two units
    nop [19]
unit:
    nop [31]
    nop [13]
window:
    jmp !osre dead          ; too short
    set x, 9
w:  jmp !osre next_run
    jmp x-- w
    set x, 1
    jmp x!=y dead           ; too long, unless it is the seal in the place of an entry lane
    push [31]               ; the word 6: the seal has begun (5 or 7: something else)
    set x, 25 [3]
q:  jmp x-- q [19]
    jmp !osre dead
    set x, 9
v:  jmp !osre sealed
    jmp x-- v
    jmp dead
sealed:
    push                    ; the word 0: the seal had its length

.program lanes              ; machine 2, page 0. ISR: a 1 above the bits of an unfinished byte
word:
    pull
parse:
    out x, 3                ; the last mask of the four: idle
    set y, 4
    jmp x!=y seal
    out null, 1
    in osr, 1               ; the exit lane: v // 2
    out null, 2
    out x, 3
    jmp !x fresh            ; the word 0x1004: a good leader
    set y, 7
    jmp x!=y damaged        ; no overlap
    out null, 1
    in osr, 1               ; the entry lane: v % 2
    push iffull
    mov x, isr
    jmp !x fresh
    jmp word
seal:
    set y, 6
    jmp x!=y damaged        ; not B alone
    mov x, osr
    jmp x-- damaged         ; it was the leader, and no idle after it
    pull
    mov x, osr
    jmp x-- parse           ; the seal was wrong, and this is the next message
    jmp pin over            ; and all wires are released
damaged:
    mov isr, null
    push                    ; 0: damaged
fresh:
    set x, 1
    mov isr, x
    jmp word
over:
    push                    ; 1 if the bytes are whole
    set pins, SEND

.program send               ; machine 2, page 1, two clocks to a tick. Pad 1 is inverted:
    set x, DELAY            ; directions 0 sink B, 1 both, 2 none, 3 A
d:  jmp x-- d [29]
    pull
    out y, 32               ; how many groups
    jmp !y back             ; no answer
    mov pindirs, null       ; the leader: 243 ticks
    set x, 7
l:  jmp x-- l [29]
gap:
    set x, 2
    mov pindirs, x [25]     ; one unit is 30 ticks
    pull ifempty
    jmp y-- group
    nop [1]
    mov pindirs, ~null [31] ; the seal: 320 ticks
    set x, 10
e:  jmp x-- e [25]
    set x, 2
    mov pindirs, x
back:
    set pins, LANES
group:
    out x, 1
    jmp x-- a               ; 1 becomes 0, and 0 all ones
a:  mov pindirs, ~x [28]
    set x, 1
    mov pindirs, x [27]
    out x, 1
    jmp x-- b
b:  mov pindirs, ~x [31]    ; two units: 56 ticks
    nop [21]
    jmp gap

.program pause              ; machine 3. Input 26 is "all wires high"
again:
    wait 1 gpio 26
    wait 0 gpio 26          ; the timeout leaves from here, and from a wire that is stuck low
    jmp again
public timeout:
    jmp pin quiet
    jmp again
quiet:
    jmp pin quiet
    irq set 4
    push noblock            ; tells the processor: forget what you have
    jmp again
"""
NAMES = dict(LANES=0, SEND=1, DELAY=13)


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    host.store_page(NAMES["LANES"], p["lanes"])
    host.store_page(NAMES["SEND"], p["send"])
    host.load_program(p["change"], 0)
    host.load_program(p["meter"], 1)
    host.load_program(p["lanes"], 2)
    host.load_program(p["pause"], 3)
    bus.write(R.PAD_IN_INV, 0b11)
    host.pin_match({0: 0, 1: 0})

    change = SMConfig.for_program(p["change"]).set_in_pins(0).set_jmp_pin(16 + 5)
    change.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    meter = SMConfig().set_tx_link()
    meter.set_in_shift(False, True, 12).set_out_shift(True, True, 3)
    lanes = SMConfig().set_tx_link().set_jmp_pin(26).set_set_pins(27, 5).set_out_pins(0, 2).set_clkdiv(2)
    lanes.set_in_shift(False, False, 8).set_out_shift(True, False, 32)
    lanes.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    pause = SMConfig().set_jmp_pin(26).set_watchdog_ticks(p["pause"].public["timeout"], 2396)
    host.sm_init(0, change, p["change"].public["idle"])
    host.sm_init(1, meter, p["meter"].public["start"])
    host.sm_init(2, lanes)
    host.sm_init(3, pause)
    host.sm_set_pindirs(2, 0b10, 0b11)              # both pads released, with pad 1 inverted
    bus.write(R.PAD_OE_INV, 0b10)
    bus.write(R.SYSCFG, 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def check(x):
    return sum((a + 1) * (j + 2) for j, a in enumerate(x)) % 256


def turned(b):
    """The four pairs of a byte in the other order: the chip sends the low end first."""
    return b >> 6 | b >> 2 & 0x0C | b << 2 & 0x30 | b << 6 & 0xC0


def answer(coded):
    """The words for machine 2: the number of groups, then four bytes to a word. 0 is silence."""
    x = coded[1:]
    n = len(x)
    if not 1 <= n <= 32 or check(x) != coded[0]:
        return [0]
    y = [a ^ x[n - 1 - j] >> 1 ^ j for j, a in enumerate(x)]
    data = [turned(b) for b in [check(y), *y]]
    count = 4 * len(data)
    data += [0] * (4 - len(data) % 4)   # a full last word needs one behind it: the chip pulls before the seal
    return [count] + [int.from_bytes(bytes(data[i:i + 4]), "little") for i in range(0, len(data), 4)]


def serve(desk):
    host = desk.host
    coded, damaged = [], True
    while True:
        waiting = host.bus.poll()           # the status byte: which queues hold a word
        if waiting & 8:                     # a message begins
            host.get(3)
            coded, damaged = [], False
        elif waiting & 4:
            word = host.get(2)
            if word >= 256:
                coded.append(word & 255)
            elif word == 0:
                damaged = True
            else:                           # the message is over; 1: with whole bytes
                words = [0] if damaged or word != 1 else answer(coded)
                host.bus.write_stream(R.sm_reg(2, R.SM_TXF), words[:4])
                for w in words[4:]:
                    host.put_blocking(2, w)
                damaged = True
