"""Brookstone (sheet 18), the device. The chip judges every wire change, the processor adds up bytes.

Machine 0  judge   measures every run of a request and checks its place in the grammar
Machine 3  watch   compares the three wires with what they may show, finds 20 us of idle
Machine 1  bytes   drops what is not data, packs eight bits to a byte, passes the verdict on
Machine 2  answer  waits the turn time, then makes every wire change of the answer

The processor gets one 16-bit word per event: 256 + byte (inverted), 6 "the request ended
properly", 0 "this request was damaged". It sends two words: 0 for silence, or 1 and four bytes.

All numbers of clocks are at 48 MHz. The windows of the judge, in clocks that the wires were seen
unchanged (a run of D ns is seen for D / 20.83 clocks, rounded down or up):

    k = 1   650 to  800 ns   legal  31 to  39   accepted  29 to  41   illegal from 27 and 43
    k = 2  1300 to 1450 ns   legal  62 to  70   accepted  60 to  72   illegal from 58 and 74
    k = 8  5200 to 5350 ns   legal 249 to 257   accepted 247 or 248 to 259, illegal from 245 and 261
    k = 12 7800 to 7950 ns   legal 374 to 382   accepted 372 to 384   illegal from 370 and 386
    idle       20000 ns      legal from 960     accepted from 957, 958 or 959, illegal to 956
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

# Input 26 is "all three wires low", input 30 "all three wires high". Both are one clock behind the pads.
# Flag 5: a wire fell after a pause (3 to 0). Flag 4: another wire than the next one leads (3 to 0).
# Flag 6: the wires changed in a way that no bit has (3 to 0).
# Flag 7: a request is over (1 to 2).
SOURCE = """
.program judge              ; JMP PIN is "all low". The watchdog ends every wait after 13 clocks at late
dead:
    mov isr, null           ; the word DAMAGED
.wrap_target
over:
    push                    ; DAMAGED, or END: that is the 3 which the seal left in ISR
public hold:
    mov x, status           ; until flag 5
    jmp !x hold
    irq clear 6
long:                       ; a leader (ISR is 0) or a seal (ISR is 3)
    set y, 28 [3]
l1: jmp y-- l1 [7]
    mov x, isr
    wait 0 irq 6            ; one wire was low, always the same
    wait 0 gpio 30          ; and still is
    wait 1 gpio 30          ; the window: all wires go high at once
    jmp !x first
.wrap
first:
    set y, 3 [5]            ; the levels CBA of a seal
    irq clear 6 [17]        ; watch objects to a wire that rises alone. Here it is the leader
bit:                        ; all wires are high, for k = 1
    wait 0 irq 4            ; the leader and the bits before were on the right wires
    wait 0 irq 6            ; and in order
    wait 1 gpio 30
    wait 0 gpio 30
    in pins, 3              ; who leads? 110 is A, 101 is B, 011 is C
    set x, 1 [25]
lead:                       ; one wire is low, for k = 1 (X = 1) or k = 2 (X = 0)
    jmp pin dead
    wait 1 gpio 26
    in x, 1                 ; the bit, inverted. The eighth one sends the word
    jmp !x short [25]
    nop [30]
short:                      ; all wires are low, for k = 2 or k = 1
    wait 1 gpio 26
    wait 0 gpio 26
    jmp bit [24]
public late:
    jmp x-- lead [16]       ; not k = 1. Perhaps k = 2
    mov x, isr              ; not k = 2 either. It may be the seal, if C leads at the start of a byte
    jmp x!=y dead [31]
    jmp long [9]

.program watch              ; JMP PIN is "all high". The watchdog ends a wait after 950 clocks at timeout
high:
    wait 0 gpio 30
    in isr, 4               ; ISR is a ring of eight places, one for each bit of a byte
    mov osr, isr
turn:
    out x, 4                ; the wire that must lead now
    mov osr, pins
    out y, 3
    jmp x!=y other
.wrap_target
same:                       ; Y is what the wires show. Until they show something else
    mov osr, pins
    out x, 3
    jmp x!=y change
.wrap
other:                      ; the wrong wire, or the C of a seal: the judge looks at flag 4 before a seal only
    irq set 4
    jmp same
change:
    jmp !x keep             ; all low: right after one wire
    jmp !y rise
bad:                        ; also the end of a leader or a seal: the judge knows when that is right
    irq set 6
    jmp pin high [1]
keep:
    mov y, x
    jmp same
rise:
    set y, 7
    jmp x!=y bad
    jmp high                ; all high: right after all low
public timeout:
    jmp pin quiet
    jmp fall                ; it fell in this very clock
quiet:
    wait 0 gpio 30 [1]      ; the timeout leaves from here again and again
fall:
    pull peek               ; the ring, always the same word
    mov isr, osr
    irq set 5 [2]
    irq clear 5
    irq clear 4
    mov osr, ::isr          ; the leader is on A, as place 7 of the ring, and 0110 reads the same backwards
    jmp turn
public start:               ; the first pause begins with the power of the wires, 46 clocks after the machines
    jmp high [16]

.program bytes
again:
    pull
    out x, 1                ; every wire that leads the first bit of a byte leaves C high
    jmp !x end
    out null, 2
b1: out x, 1                ; behind each bit stand the three levels, which watch has checked
    in x, 1
    out null, 3
    jmp !osre b1
    set y, 1
    in y, 8
    push                    ; 256 + byte
    jmp again
end:
    irq set 7
    in osr, 16              ; 6 for END, 0 for DAMAGED
    push
    jmp again

.program answer             ; SET and OUT move the directions of A, B, C. ISR is the ring B C A B C A B C
again:
    wait 1 irq 7
    set x, 26
w1: jmp x-- w1 [7]          ; no earlier than the sheet allows
    pull
    out x, 8
    jmp !x again            ; silence
    pull                    ; four bytes
    set pindirs, 2 [31]     ; the leader is on B: 284 clocks
    set x, 30
a1: jmp x-- a1 [7]
    nop [2]
    set pindirs, 0 [31]     ; 34
bit:
    in isr, 4
    mov pindirs, isr [31]   ; one wire: 34 for a 0, 66 for a 1
    out x, 1
    jmp !x nought
    jmp both
nought:
    set pindirs, 7
both:
    nop [30]
    set pindirs, 7 [31]     ; all wires until 100
    jmp !osre more [1]
    set pindirs, 0 [31]     ; 34
    nop [1]
    set pindirs, 1 [31]     ; the seal is on A: 378
    set x, 30
e1: jmp x-- e1 [10]
    nop [3]
    set pindirs, 0
    jmp again
more:
    set pindirs, 0 [31]     ; 34
    jmp bit
"""


def ring(places):
    """Eight nibbles, turned right by one before each use."""
    return sum(place << 4 * ((i + 1) % 8) for i, place in enumerate(places))


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble(SOURCE)
    for sm, name in enumerate(("judge", "bytes", "answer", "watch")):
        host.load_program(p[name], sm)
    host.pin_match({0: 0, 1: 0, 2: 0})
    host.pin_match({0: 1, 1: 1, 2: 1}, second=True)

    judge = SMConfig.for_program(p["judge"]).set_in_pins(0).set_jmp_pin(26).set_in_shift(False, True, 32)
    judge.set_mov_status(False, 0).set_status_irq(5).set_watchdog_ticks(p["judge"].public["late"], 13)
    data = SMConfig.for_program(p["bytes"]).set_in_shift(True, False, 32).set_out_shift(False, False, 32)
    data.set_tx_link().set_host_width(16, rx_top=True)
    answer = SMConfig.for_program(p["answer"]).set_in_shift(True, False, 32).set_out_shift(True, False, 32)
    answer.set_out_pins(0, 3).set_set_pins(0, 3)
    watch = SMConfig.for_program(p["watch"]).set_in_pins(0).set_jmp_pin(30).set_in_shift(True, False, 32)
    watch.set_out_shift(True, False, 32).set_tx_peek().set_watchdog_ticks(p["watch"].public["timeout"], 950)

    host.sm_init(0, judge, p["judge"].public["hold"])
    host.sm_init(1, data)
    host.sm_init(2, answer)
    host.sm_init(3, watch, p["watch"].public["start"])
    host.sm_exec(3, isa.encode_jmp(isa.JMP_ALWAYS, p["watch"].public["start"], 31))    # 31 clocks more
    host.put(3, ring([6, 5, 3, 6, 5, 3, 6, 5]))     # levels CBA with A, B, C, A, B, C, A, B low
    host.put(2, ring([2, 4, 1, 2, 4, 1, 2, 4]))     # directions CBA for B, C, A, B, C, A, B, C
    host.sm_exec(2, isa.encode_pull())
    host.sm_exec(2, isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_OSR))
    host.sm_exec(2, isa.encode_jmp(isa.JMP_ALWAYS, 0))
    bus.write(R.INTE, 1 << 1)                       # the interrupt pin: machine 1 has a word
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def check(x):
    return (sum((a % 17) * (a // 17 + 1) for a in x) + x[0]) % 256


def serve(desk):
    host, coded, state = desk.host, [], [255, 0]
    txf = R.sm_reg(2, R.SM_TXF)
    while True:
        if not desk.interrupt():
            desk.run(1)
            continue
        word = host.get(1)
        if word >> 8:
            coded.append(word & 255 ^ 255)
            continue
        x, reply = coded[1:], [0]
        if word and 2 <= len(coded) <= 33 and coded[0] == check(x):
            state = [min(state[0], min(x)), max(state[1], max(x))]
            y = [state[0], state[1], (max(x) - min(x) + x[0]) % 256]
            reply = [1, int.from_bytes(bytes([check(y), *y]), "little")]
        host.bus.write_stream(txf, reply)
        coded = []
