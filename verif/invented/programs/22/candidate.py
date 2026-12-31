"""Painted Fin, sheet 22: the chip is the device.

Machine 0  edges    sees every change of A and C, and 20 us of idle
Machine 1  judge    measures every run and checks the order of the masks with a table in the store
Machine 2  bytes    sees every change of B, turns runs into bytes, objects to a mask that cannot be
Machine 3  answer   makes every wire change of the answer

The chip decides whether a request was well formed. It shows this on pads 12 and 13:
0 nothing yet or damaged, 1 the leader was good and bytes follow, 2 the request ended properly.
The processor sees these signs and whole bytes. It checks c, keeps s and calculates the answer.

Inside the chip a wire that is low reads 1 (PAD_IN_INV), so the pads read as the masks of the sheet.
Input 26 is "A low and C high", input 30 is "all high".
Flags: 0 the mask has changed, 1 it was idle for 20 us, 2 the request was good, 4 the leader was good.
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

SOURCE = """
.program edges              ; machine 0, JMP PIN is "all high"
.wrap_target
rest:
    wait 0 gpio 30          ; the timeout leaves from here
changed:
    irq set 0
    mov osr, pins           ; did A fall, or C?
    out null, 26
    out x, 1
    jmp !x center
    wait 0 gpio 26
    irq set 0
    jmp pin rest            ; after the leader
center:
    wait 1 gpio 30
    irq set 0 [1]           ; as long as the other way to `rest`
.wrap
public timeout:
    jmp pin quiet
    jmp center              ; a wire is stuck
quiet:
    irq set 1
still:
    jmp pin still
    jmp changed

.program judge              ; machine 1, JMP PIN is flag 0. OSR holds the kind of the run
public bad:                 ; 0
    set pins, 0
    jmp quiet
done:                       ; 2
    jmp good
lead:                       ; 3
    irq set 4
single:                     ; 4: a run of length 1 begins one clock later
    set pins, 1
run:                        ; 5
    out x, 8                ; half the clocks until the change may come
early:
    jmp pin bad
    jmp x-- early
    set x, 4
window:                     ; 10 clocks in which it must come
    jmp pin edge
    jmp x-- window
    jmp bad
good:
    set pins, 2
    irq set 2
public quiet:
    irq clear 1
    wait 1 irq 1
    irq clear 0
    mov osr, null
    wait 1 gpio 16
edge:
    in osr, 5               ; the run that ended
    in pins, 3              ; and the mask that follows
    irq clear 0
    push
    pull                    ; the store holds the rules
    out pc, 3

.program bytes              ; machine 2, JMP PIN is flag 0
    jmp pin same            ; mask 0
    jmp pin first           ; 1
    jmp alarm               ; 2
    jmp pin first           ; 3
    jmp pin second          ; 4
    jmp alarm               ; 5
    jmp pin second          ; 6
alarm:                      ; 7, or B changed alone
    irq set 0               ; one change too many: the judge will not accept it
same:
    mov y, x
.wrap_target
public look:
    mov osr, pins
    out x, 3
    jmp x!=y other
.wrap
other:
    mov pc, x
first:
    mov y, x
    mov x, status
    jmp !x bit
    irq clear 4             ; the first run of the body
    mov isr, null
    jmp bit
second:
    mov y, x
bit:
    mov osr, y
    out null, 1
    in osr, 1
    push iffull noblock
    jmp look

.program answer             ; machine 3, a tick is two clocks. Side-set is A and B, OUT is C
.side_set 2 pindirs
again:
    wait 1 irq 2        side 0
    set x, 31           side 0
w:  jmp x-- w           side 0 [3]
    out x, 8            side 0      ; from the processor: 0 is silence
    jmp !x again        side 0
    set x, 16           side 1      ; leader, 142 ticks
l:  jmp x-- l           side 1 [7]
    nop                 side 1 [4]
    nop                 side 0 [7]  ; 33
    nop                 side 0 [7]
    nop                 side 0 [7]
    nop                 side 0 [6]
group:
    out x, 1            side 0
    out y, 1            side 0
    mov pindirs, x      side 1 [7]  ; 16
    nop                 side 1 [7]
    mov pindirs, y      side 2 [7]  ; 16
    nop                 side 2 [7]
    set pindirs, 0      side 0 [7]  ; 16 or 32
    jmp x!=y long       side 0
short:
    jmp !osre group     side 0 [4]
    nop                 side 0 [2]
    set x, 22           side 2      ; seal, 189
s:  jmp x-- s           side 2 [7]
    nop                 side 2 [3]
    jmp again           side 0
long:
    nop                 side 0 [7]
    jmp short           side 0 [7]
"""

BAD, DONE, LEAD, SINGLE, RUN = 0, 2, 3, 4, 5  # where the table sends the judge
# Half the clocks before the window, for each length k. The windows lie in the middle between what must
# be taken and what must not, also when the store answers a clock late because the processor uses the bus.
FIRST = {1: 8, 2: 24, 8: 117, 12: 180}


def table():
    """For each kind of run (5 bits) and the mask that ends it (3 bits): what to do, how long the
    next run must last, and its kind."""
    kinds = ["idle", "leader", "gap"]
    for g in range(4):
        kinds += [("low", g, 0), ("low", g, 1), ("high", g, 0), ("high", g, 1), ("rest", g)]
    kinds.append("seal")
    number = {kind: i for i, kind in enumerate(kinds)}
    words = [BAD] * 256

    def rule(kind, mask, handler, after="idle", k=1):
        if handler == RUN and k == 1:
            handler = SINGLE
        words[number[kind] << 3 | mask] = handler | FIRST[k] << 3 | number[after] << 11

    rule("idle", 1, RUN, "leader", 8)
    rule("leader", 0, LEAD, "gap", 2)
    words[number["leader"] << 3] -= 1 << 3  # `lead` takes two clocks more than `run`
    for b in (0, 1):
        rule("gap", 1 + 2 * b, RUN, ("low", 0, b))
        for g in range(4):
            for c in (0, 1):
                rule(("low", g, b), 4 + 2 * c, RUN, ("high", g, b ^ c))
            rule(("high", g, b), 0, RUN, ("rest", g), 1 + b)
            rule(("rest", g), 1 + 2 * b, RUN, ("low", (g + 1) % 4, b))
    rule(("rest", 3), 4, RUN, "seal", 12)
    rule("seal", 0, DONE)
    return words


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble(SOURCE)
    for sm, name in enumerate(("edges", "judge", "bytes", "answer")):
        host.load_program(p[name], sm)
    host.store_write(0, table())
    bus.write(R.PAD_IN_INV, 0x7)
    host.pin_match({0: 1, 2: 0})
    host.pin_match({0: 0, 1: 0, 2: 0}, second=True)
    edges = SMConfig.for_program(p["edges"]).set_in_pins(0).set_jmp_pin(30).set_out_shift(True, False, 32)
    edges.set_watchdog_ticks(p["edges"].public["timeout"], 954)
    judge = SMConfig.for_program(p["judge"]).set_in_pins(0).set_jmp_pin(16).set_set_pins(12, 2)
    judge.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    data = SMConfig.for_program(p["bytes"]).set_in_pins(0).set_jmp_pin(16).set_status_irq(4)
    data.set_in_shift(False, False, 8).set_out_shift(True, False, 32).set_fifo_join("rx").set_host_width(8)
    answer = SMConfig.for_program(p["answer"]).set_out_pins(2, 1).set_set_pins(2, 1).set_sideset_pins(0)
    answer.set_clkdiv(2).set_out_shift(False, True, 8).set_fifo_join("tx").set_host_width(8)
    host.sm_init(0, edges)
    host.sm_init(1, judge, p["judge"].public["quiet"])
    host.sm_set_pindirs(1, 0x3000, 0x3000)
    host.sm_init(2, data, p["bytes"].public["look"])
    host.sm_init(3, answer)
    host.look_up(1)
    bus.write(R.INTE, 1 << 2)                       # the interrupt pin: machine 2 has a byte
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def swapped(b):
    """The runs of a group carry its low bit first, a byte its high group first."""
    return (b & 0x55) << 1 | b >> 1 & 0x55


def coded(x):
    return [sum((j + 1) * (b // 2) + b % 2 for j, b in enumerate(x)) % 256, *x]


def serve(desk):
    host, state, got, before = desk.host, [0, 0, 0], [], 0
    queue = R.sm_reg(3, R.SM_TXF)
    while True:
        if desk.interrupt():
            got.append(swapped(host.get(2)))
            continue
        desk.run(1)
        sign = desk.flag(12) | desk.flag(13) << 1
        if sign == before:
            continue
        before = sign
        if sign == 1:
            got = []
        elif sign == 2:
            x = got[1:]
            if not 1 <= len(x) <= 32 or coded(x) != got:
                host.put(3, 0)
                continue
            y = []
            for a in x:
                state = state[1:] + [a]
                y.append((a + sorted(state)[1]) % 256)
            send = [1] + [swapped(b) for b in coded(y)]
            host.bus.write_stream(queue, send[:8])
            for b in send[8:]:
                while not host.bus.poll() & 0x80:   # the status byte: is there room for machine 3?
                    pass
                host.put(3, b)
