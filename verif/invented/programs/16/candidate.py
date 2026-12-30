"""Nighthawk, sheet 16: the device. The chip measures and decodes, the processor adds up.

Machine 0  runs     cuts the wires into groups, measures every run, one word per group
Machine 1  digits   is it a legal pair of masks? Which symbol?
Machine 2  bytes    checks the gap against the symbol before, makes bytes, sends the answer
                    (three pages of the store: bytes, verdict, send)
Machine 3  guard    finds 20 us of idle, measures the leader, finds runs that are too short

The processor gets one 16-bit word per byte (its bits inverted, 0xFF above the first of a
message) and the word 0x0300, "the message ended properly". It gives back 0, "silence", or
0xFFFF, "answer", and then the coded bytes (inverted, with a bit "more follow" below each).

Times below are clocks at 48 MHz. An edge is at clock e when `jmp pin` and `in` can first see it.
Input pins 26 (all four wires high) and 30 (only D low) show it one clock later.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

LEAD, BAD = 4, 5            # flags: "a leader, 212 clocks old" (3 to 0), "a run was too short" (3 to 2)

SOURCE = """
.define LEAD 4
.define BAD 5
.define VERDICT 1
.define SEND 2
.define BYTES 0

.program runs               ; machine 0. IN base 26: a sample is D C B A 0 (only D low) 0 0 0 (idle)
                            ; every wait has 12 clocks, then the watchdog goes to `late`
.wrap_target
    jmp !x dead
    irq clear LEAD [28]     ; 215 to 217 after the leader's edge
    mov isr, ~null
    jmp pin dead            ; e + 245 to e + 247: the leader was too short
    push noblock            ; the word START
    mov osr, null
fall_idle:                  ; the end of the second mask, or of the leader
    wait 1 gpio 26          ; e + 1. After the leader: to e + 259 to e + 261
    in osr, 10              ; the sample of the second mask
    set x, 31 [25]          ; 31 less the units of idle after the first
more:
    wait 1 gpio 26          ; e + 29, 60, 91: still idle?
    wait 0 gpio 26          ; to e + 41, 72, 103
    in x, 12
    push noblock            ; the word of the group before: two samples and the idle after them
    set y, 29 [22]
    jmp first
seal:                       ; from `late`: only D is low. This is address 15
    jmp y-- late [9]        ; e + 43. Look again every 11 clocks
    wait 1 gpio 30          ; e + 372
    wait 1 gpio 26          ; e + 373 to e + 384
    in pins, 10
    in null, 12
    push noblock            ; the word END: samples "only D low" and "idle". No group can give this
    jmp dead
first:
    in pins, 10             ; e + 28: the sample of the first mask
    jmp pin a_high          ; between the two masks all four wires change
    wait 1 gpio 0 [26]
    jmp second
a_high:
    wait 0 gpio 0 [27]
second:
    mov osr, pins           ; e + 28
    jmp fall_idle
public late:
    mov pc, ~pins           ; 30: idle, 15: only D low, 31: anything else
gap:                        ; address 30
    jmp x-- more [16]
dead:                       ; address 31
    mov x, status
.wrap

.program digits             ; machine 1
other:                      ; not a symbol
    in x, 4
    in y, 5
    push                    ; END gives 7 << 5
.wrap_target
public dead:                ; nothing counts until the next START
    pull
is_start:
    mov x, ~osr
    jmp x-- dead
start:
    mov isr, ~null
    push
    pull
    mov x, osr
    set y, 29               ; the leader's word: no samples, three units of idle
    jmp x!=y is_start
tok:
    pull
    mov x, ~osr
    jmp !x start            ; START: the message before broke off
    out x, 4                ; levels D C B A in the first mask: one is high
    out null, 6
    mov osr, ~osr
    out y, 4                ; in the second mask: the same one is low
    jmp x!=y other
    out null, 13
    out isr, 5              ; units of idle, less one
    mov osr, ::x
    set y, 3
next_bit:
    out x, 1
    jmp !x low_bit
    mov x, osr
    jmp x-- dead            ; a second one
    in y, 2                 ; 3 - v
    push
    jmp tok
low_bit:
    jmp y-- next_bit
.wrap

.program bytes              ; machine 2, page 0
dead:
    pull
    mov x, ~osr
    jmp x-- dead
start:
    set y, 3                ; p = 0
    mov isr, ~null          ; the first byte gets ones above it
group:
    pull
    out x, 24
    jmp x-- start
    out x, 1
    jmp x-- end
    out x, 5
    jmp !x single
    jmp x-- double          ; two units: the same symbol again
double:
    jmp x-- dead
    out x, 2
    jmp x!=y dead
good:
    in x, 2
    mov y, x
    push iffull noblock
    jmp group
single:
    out x, 2
    jmp x!=y good
    jmp dead
end:                        ; what comes after the end does not count: look at BAD now
    jmp pin dead
    set pins, VERDICT

.program verdict            ; machine 2, page 1
    mov x, ::osr
    set y, 3
    jmp x!=y silent         ; not the word END
    in y, 6                 ; six bits more push a byte that is not whole
    push iffull noblock
    mov x, isr
    jmp x!=y silent
    in null, 8
    push                    ; to the processor: 0x0300, the message ended properly
    pull
    mov x, osr
    jmp !x silent
    set pins, SEND
silent:
    set pins, BYTES

.program send               ; machine 2, page 2. ISR = 1 << (3 - v) is the pad of the symbol
    set x, 8                ; D
    mov pindirs, x [27]     ; leader, 284
    set x, 7 [31]
a:  jmp x-- a [27]
    mov pindirs, null [31]  ; idle, 96 to 99
    set y, 3 [31]
    nop [26]
byte:
    pull
digit:
    out x, 2                ; 3 - v
    mov isr, null
    in status, 1            ; always 1
    mov pc, ~x              ; 28 to 31
.wrap_target
    mov pindirs, isr [31]   ; 32
    mov pindirs, null [24]  ; 32 to 38, or 63 to 69
    jmp x!=y other
    nop [30]
other:
    mov y, x
    jmp !osre digit
    out x, 1
    jmp x-- byte
    set x, 1 [3]            ; A
    mov pindirs, x [25]     ; seal, 378
    set x, 9 [31]
b:  jmp x-- b [31]
    mov pindirs, null
    set pins, BYTES
"""

SHIFTS = """
.program shifts             ; the end of page 2, addresses 28 to 31
    in null, 1
    in null, 1
    in null, 1
    mov pindirs, ~isr [31]  ; 32
.wrap
"""

GUARD = """
.define LEAD 4
.define BAD 5
.program guard              ; machine 3. ISR holds the last eight samples
public idle:                ; e + 4 to e + 7
    nop [22]
    jmp pin rest
short:
    irq set BAD
changed:                    ; an edge, seen 0 to 3 clocks late. ISR has the first sample after it
    jmp pin idle
    set x, 6
p1: in pins, 4
    jmp pin short           ; idle, and too early
    jmp x-- p1
    mov y, isr
    in pins, 4              ; e + 27 to e + 29
    jmp pin short
    mov x, isr
    jmp x!=y short          ; nine samples are not the same
.wrap_target
steady:
    in pins, 4
    mov x, isr
    jmp x!=y changed
.wrap
rest:
    wait 0 gpio 26          ; after 20 us of idle the watchdog goes to `armed`
    jmp steady
public armed:
    irq clear BAD
a1: jmp pin a1              ; e + 1: a message begins
    set y, 14
    mov osr, null
a2: mov isr, null           ; e + 4, 26 times: only A is low
    in pins, 4
    jmp pin short
    mov x, isr
    jmp x!=y short
    out null, 1
    jmp pin short
    jmp !osre a2
    irq set LEAD            ; e + 212
    jmp changed
"""
IDLE = 930


def reply(state, coded):
    """The processor's part: (new state, coded bytes of the answer or None)."""
    if not 2 <= len(coded) <= 33 or check(coded[:-1]) != coded[-1]:
        return state, None
    y = []
    for a in coded[:-1]:
        y.append((a - state) % 256)
        state = (3 * state + a + 2) // 4
    return state, y + [check(y)]


def check(x):
    return (sum((1 << j % 8) * bin(a).count("1") for j, a in enumerate(x)) + sum(x)) % 256


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble(SOURCE)
    guard, shifts = assemble(GUARD)["guard"], assemble(SHIFTS)["shifts"]
    host.load_program(p["runs"], 0)
    host.load_program(p["digits"], 1)
    host.load_program(p["bytes"], 2)
    host.load_program(guard, 3)
    for page, name in enumerate(("bytes", "verdict", "send")):
        words = list(p[name].instructions)
        words += [0] * (32 - len(words))            # never reached
        if name == "send":
            words[28:] = shifts.instructions
        host.store_write(32 * page, words)
    host.pin_match({0: 1, 1: 1, 2: 1, 3: 1})
    host.pin_match({0: 1, 1: 1, 2: 1, 3: 0}, second=True)

    runs = SMConfig.for_program(p["runs"]).set_in_pins(26).set_jmp_pin(0)
    runs.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    runs.set_mov_status(False, 0).set_status_irq(LEAD)
    runs.set_watchdog_ticks(p["runs"].public["late"], 12)
    digits = SMConfig.for_program(p["digits"]).set_tx_link()
    digits.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    answer = SMConfig().set_wrap(p["send"].wrap_target, 31).set_jmp_pin(16 + BAD).set_tx_link()
    answer.set_in_shift(False, False, 8).set_out_shift(False, False, 8)
    answer.set_set_pins(27, 5).set_out_pins(0, 4).set_mov_status(False, 15).set_host_width(16)
    answer.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    watch = SMConfig.for_program(guard).set_in_pins(0).set_jmp_pin(26)
    watch.set_in_shift(False, False, 32).set_out_shift(False, False, 26)
    watch.set_watchdog_ticks(guard.public["armed"], IDLE)

    host.sm_init(0, runs, 31)
    host.sm_init(1, digits, p["digits"].public["dead"])
    host.sm_init(2, answer)
    host.sm_init(3, watch)
    host.sm_exec(3, isa.encode_jmp(isa.JMP_ALWAYS, guard.public["idle"]) | 20 << 8)
    # This machine starts 43 clocks before the wires have power, and 20 are added here. So only
    # the first message may come up to 0.55 us early. All 43 would leave no margin for a legal one.
    bus.write(R.INTE, 1 << 2)                       # interrupt: a word from machine 2
    bus.write(R.SYSCFG, 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def serve(desk):
    host = desk.host
    state, coded = 128, []
    while True:
        while not desk.interrupt():
            desk.run(4)
        word = host.get(2)
        if word != 0x0300:
            if word >> 8:                           # the first byte of a message
                coded = []
            coded.append(~word & 255)               # the chip sends 3 - v for v
            continue
        state, answer = reply(state, coded)
        coded = []
        if answer is None:
            host.put(2, 0)
            continue
        host.put(2, 0xFFFF)                         # answer. The rest is due 380 clocks after the start
        words = [(~b & 255) << 8 | (i + 1 < len(answer)) << 7 for i, b in enumerate(answer)]
        host.bus.write_stream(R.sm_reg(2, R.SM_TXF), words[:4])     # the queue holds four
        for w in words[4:]:
            while not host.bus.poll() & 1 << 4 + 2:
                pass
            host.put(2, w)
