"""Brass Orchard, the device. The chip judges every run and sends every edge; the processor adds up bytes.

Machine 0  watch   measures the leader; after it no run may be shorter than 28 clocks
Machine 1  body    follows the four runs of every bit, makes bytes, measures the seal
Machine 2  answer  waits out the turn, asks for the verdict, sends the answer
Machine 3  pause   finds 20 us of idle, and says when a run after idle is not mask 2 all the time

All numbers of clocks are at 48 MHz (650 ns = 31.2, 800 ns = 38.4). The wires are inverted at the
pads, so that a 1 is a wire that is pulled low and pads 0 and 1 read as the mask. Input 26 is
"mask 3" and input 30 is "mask 0"; both are one clock older than the pads.
Flags: 4 "not mask 2, or not any more" (3 to 1), 5 "a fall after a pause" (3 to 0),
6 "the request ended properly" (1 to 2), 7 "a run was too short" (0, looked at by 2).
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

SOURCE = """
.program watch              ; machine 0. JMP PIN is flag 5
lead:                       ; 9 to 11 clocks after the fall
    irq clear 5
    irq clear 7
    set y, 1
    mov osr, null [12]
l1: out null, 1 [1]         ; 32 times 7 clocks: the mask must stay 1
    mov isr, null
    in pins, 2
    mov x, isr
    jmp x!=y run
    jmp !osre l1
    wait 1 gpio 30          ; released in the last 10 clocks, or the timeout leaves for run
    mov isr, ~null
    push noblock            ; to machine 1: here begins a message
    mov x, null
public run:                 ; the mask changed to X. That was seen 0 to 2 clocks late, 3 clocks ago
    mov y, x
    jmp pin lead [4]
    mov osr, pins
    out x, 2
    jmp x!=y short [6]
    mov osr, pins
    out x, 2
    jmp x!=y short [6]
    mov osr, pins           ; 27 clocks after the change was seen
    out x, 2
    jmp x!=y short
.wrap_target
    mov osr, pins
    out x, 2
    jmp x!=y run
.wrap
short:
    irq set 7
    jmp run

.program body               ; machine 1, all 32 words. JMP PIN is "mask 3". Y is the mask that must come
start:                      ; every wait for a change begins 30 clocks after the change before it
    pull
    in osr, 32              ; the word START. It also drops the bits of an unfinished byte
    set y, 1 [23]
.wrap_target
    wait 0 gpio 30 [3]      ; mask 0 ends
    irq clear 4 [3]         ; from now on machine 3 says when it is not mask 2
    mov osr, pins
    out x, 2
    jmp x!=y seal [10]      ; not the group before: only the seal may be here
    set x, 0 [8]            ; marks this run
    wait 1 gpio 26 [27]
    mov osr, ~y             ; a short mask 3 means: the other value
    out y, 2
three:
    wait 0 gpio 26 [7]
    mov osr, pins
    out x, 2
    jmp x!=y start
    in y, 1 [18]            ; the inverted bit
    wait 1 gpio 30 [29]
.wrap
long:                       ; 43 clocks of mask 3
    mov osr, ~y             ; a long one means: the same value
    out y, 2 [15]
    jmp pin three
public late:                ; 11 clocks of waiting were not enough
    jmp x-- start           ; X becomes -1, so there is no second time
    jmp pin long
    out null, 2 [9]         ; two turns less for the seal
seal:                       ; 21 clocks after the change, or 53
    out null, 1 [14]        ; 22 (or 20) times 16 clocks
    jmp !osre seal
    wait 0 irq 4            ; 373 clocks after the change it is still mask 2, and always was
    wait 1 gpio 30          ; and it ends before clock 385
    in y, 7                 ; sends a word if a byte was unfinished
    mov x, isr
    jmp !x start
    irq set 6               ; word 31: the next one is start

.program answer             ; machine 2. JMP PIN is flag 7. An answer has its masks on the other wires: 1 is B, 2 is A
.wrap_target
again:
    wait 1 irq 6 [20]
    jmp pin again           ; a run was too short, perhaps the very last one
    mov pins, ~null         ; pad 12 tells the processor
    set x, 28
w1: jmp x-- w1 [6]
    out x, 32               ; the verdict. This waits for it
    mov pins, null
    jmp !x again
    set y, 0                ; Y is the group before
    set pindirs, 2 [26]     ; the leader, 284 clocks. The four bytes come meanwhile at the latest
    set x, 7
w2: jmp x-- w2 [31]
    set pindirs, 0 [31]     ; 33 to 34
bit:
    jmp !y b0
    set pindirs, 1 [31]     ; 32 or 33
    jmp both
b0: set pindirs, 2 [31]
both:
    set pindirs, 3 [30]     ; 35, or 66 if the group is the same again
    out x, 1
    jmp x!=y other
    nop [30]
other:
    mov y, x
    jmp !y c0
    set pindirs, 1 [31]
    jmp none
c0: set pindirs, 2 [31]
none:
    set pindirs, 0 [31]
    jmp !osre bit
    set pindirs, 1 [31]     ; the seal, 378 clocks
    set x, 9 [25]
w3: jmp x-- w3 [31]
    set pindirs, 0
.wrap

.program pause              ; machine 3. JMP PIN is "mask 0"
again:
    wait 1 gpio 30
.wrap_target
    wait 0 gpio 30          ; the timeout leaves from here, and from wires that stay low
    set y, 2
look:                       ; every second clock: still not idle? Every eighth: still mask 2?
    jmp pin idle
    mov osr, pins
    jmp pin idle
    out x, 2
    jmp pin idle
    jmp x!=y other
    jmp pin idle
    jmp look
idle:
    irq set 4
.wrap
other:
    irq set 4
    jmp again
public timeout:
    jmp pin quiet
    jmp again
quiet:
    jmp pin quiet
    irq set 5
    jmp other               ; with flag 4 set, a gap that is too long can not pass for a seal
"""


def reply(coded, state):
    """The four coded bytes of the answer, or None. Changes the state if the request is valid."""
    x = coded[-2::-1]
    if not 1 <= len(x) <= 32 or check(x) != coded[-1]:
        return None
    for a in x:
        state[a >> 7] = (state[a >> 7] + 1) % 256
    y = [state[0], state[1], x[-1]]
    return y[::-1] + [check(y)]


def check(x):
    return sum((a << 1 & 255 | a >> 7) ^ j for j, a in enumerate(x)) % 256


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble(SOURCE)
    for sm, name in enumerate(("watch", "body", "answer", "pause")):
        host.load_program(p[name], sm)
    bus.write(R.PAD_IN_INV, 0x3)
    host.pin_match({0: 1, 1: 1})
    host.pin_match({0: 0, 1: 0}, second=True)

    watch = SMConfig.for_program(p["watch"]).set_in_pins(0).set_jmp_pin(16 + 5)
    watch.set_out_shift(True, False, 32).set_in_shift(False, False, 32)
    watch.set_watchdog_ticks(p["watch"].public["run"], 10)
    body = SMConfig.for_program(p["body"]).set_in_pins(0).set_jmp_pin(26)
    body.set_in_shift(False, True, 8).set_out_shift(True, False, 24)
    body.set_watchdog_ticks(p["body"].public["late"], 11).set_tx_link().set_host_width(16)
    answer = SMConfig.for_program(p["answer"]).set_set_pins(0, 2).set_out_pins(12, 1).set_jmp_pin(16 + 7)
    answer.set_out_shift(False, True, 32)
    pause = SMConfig.for_program(p["pause"]).set_in_pins(0).set_jmp_pin(30).set_out_shift(True, False, 32)
    pause.set_watchdog_ticks(p["pause"].public["timeout"], 955)

    host.sm_init(0, watch, p["watch"].public["run"])
    host.sm_init(1, body)
    host.sm_init(2, answer)
    host.sm_init(3, pause)
    bus.write(R.INTE, 1 << 1)                       # the interrupt pin: machine 1 has a word
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def serve(desk):
    host, state, coded = desk.host, [0, 0], None
    while True:
        desk.run(1)
        if desk.interrupt():
            word = host.get(1)
            if word > 255:                          # a new message: forget what was left of the last one
                coded = []
            elif coded is not None:
                coded.append(word ^ 255)            # the chip sends the bits inverted
        elif coded is not None and desk.flag(12):   # the message ended properly
            y = reply(coded, state)
            host.bus.write_stream(R.sm_reg(2, R.SM_TXF), [0] if y is None else [1, int.from_bytes(bytes(y), "big")])
            coded = None
