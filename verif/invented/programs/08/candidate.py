"""Ochre Bell, answered by the chip alone. The processor does nothing after setup.

Machine 0  body   measures every run after the leader and makes a two-bit group of each pulse
Machine 1  bytes  makes bytes of the groups, adds them up, passes them on
Machine 2  store  keeps the bytes in the store, checks the frame, sends the answer (nine pages)
Machine 3  guard  finds 50 us of idle, measures the leader, and watches that every pulse is
                  exactly one of the two legal masks from its first clock to its last

All numbers of clocks are at 48 MHz (20.83 ns). The four pads are inverted on the way in, so a
wire that is low reads 1. Pin 26 is "all four wires released", pin 30 "only A is low".

Names used below. The coded frame is b[0..n]: evens of the payload, check, odds. The check is
b[m] with m = (n + 1) // 2. L = b[p] is the last payload byte: p = n if n is even, else m - 1.
Taking the position off every payload byte lowers the check by 3 * n * (n - 1) // 2, so
    answer[i] = b[i] - 2 * i                  for i < m
    answer[m] = b[m] - 3 * n * (n - 1) // 2
    answer[i] = b[i] - 2 * (i - m - 1) - 1    for i > m
The store keeps E[i] = b[i] + 128 - 2 * i at slot 63 - i. When the last byte has come, the
counter Y of machine 2 is 62 - n, and all tables that depend on n are indexed by it.
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

# IRQ flags: 4 BAD "a pulse was not one legal mask, or the leader was wrong", 5 LEAD "the leader
# is about to end". STATUS of machine 1 is BAD, STATUS of machine 0 is LEAD.
SOURCE = """
.program body               ; machine 0. JMP PIN and WAIT look at pin 26, IN pins at B. OSR = 253
public late:                ; the timeout of both waits: idle, or a pulse longer than 70 clocks
    set x, 15
p3: jmp pin hold            ; low for 71 to 102: wrong
    jmp x-- p3
    set x, 8
p4: jmp pin long            ; to 121
    jmp x-- p4
    mov x, osr
p5: jmp pin hold            ; to 630: wrong
    jmp x-- p5
    set x, 8
p6: jmp pin seal            ; to 649
    jmp x-- p6
public hold:                ; wait for the end of a good leader
    mov x, status
    jmp !x hold
    mov isr, x              ; the word START
.wrap_target
    wait 1 gpio 26          ; the pulse ends. Timeout at 71
    in null, 1
send:
    push
    set x, 22
g1: jmp pin g2
    jmp hold                ; idle for 48 or less
g2: jmp x-- g1
    wait 0 gpio 26          ; timeout at 70
    set x, 23
    in pins, 1              ; the high bit of the group
p1: jmp pin hold            ; low for 49 or less
    jmp x-- p1
.wrap
long:
    in osr, 1
    jmp send
seal:
    in null, 2              ; the word END is 4. A seal on A gives 0: one more group, and no END
    push
    jmp hold

.program guard              ; machine 3. JMP PIN is pin 30. ISR = 205
public rest:
    wait 0 gpio 26          ; the timeout, 50 us of idle, leaves for quiet
    mov y, pins
    mov osr, y
    out x, 4
    jmp x-- a
a:  jmp !x same             ; only A
    jmp x-- b
b:  jmp !x same             ; only B
bad:
    irq set 4 [3]
    mov y, pins
.wrap_target
same:
    mov x, pins             ; two clocks a turn, all four wires
    jmp x!=y moved
.wrap
moved:
    mov osr, pins
    out x, 4
    jmp !x rest             ; released
    jmp bad                 ; from one mask to another
public quiet:
    wait 0 gpio 26          ; the leader begins
    irq clear 4
    mov x, isr
l1: jmp pin l2
    jmp moved
l2: jmp x-- l1
    irq set 5 [2]           ; machine 0 waits for the end from 419 or 420 on
    irq clear 5
    jmp pin l3
    irq set 4               ; it was low for 419 or less
    jmp moved
l3: set x, 9
l4: jmp pin l5
    jmp moved               ; a good leader
l5: jmp x-- l4
    jmp bad                 ; low for 440 or more

.program bytes              ; machine 1. Y = -(sum of the bytes + 5 for each)
begin:
    mov y, null
.wrap_target
    set x, 1
    in x, 1                 ; a marker above the groups
more:
    pull
    in osr, 2               ; lowest group first, shifting right
    out null, 2
    out x, 1
    jmp !x group
    out x, 1
    jmp !x end
    mov isr, ~null          ; START
    push
    jmp begin
group:
    mov osr, isr
    out null, 23
    out x, 1
    jmp !x more             ; the marker is not there yet
    push                    ; byte at 31..24, marker at 23, zeros
    out x, 2
s1: jmp y-- s2
s2: jmp x-- s1
    out x, 6
s3: jmp y-- s4
s4: jmp y-- s5
s5: jmp y-- s6
s6: jmp y-- s7
s7: jmp x-- s3
.wrap
end:                        ; sum at 31..24, BAD at 23, marker at 20 if there is no odd group
    in status, 1
    in y, 8
    push
    jmp more

.program recv               ; machine 2, page 0
r0: pull
    out x, 20
    jmp !x clean
    out null, 3             ; START, or END with an odd group: begin again
    out y, 6                ; 63
    jmp r0
clean:
    out x, 1
    jmp !x byte
    set pins, V1
byte:
    out null, 3
    mov x, ~osr
    mov isr, y
c1: jmp x-- c2              ; ~x goes up by 2 * (Y + 1)
c2: jmp x-- c3
c3: jmp y-- c1
    mov y, isr
    mov osr, ~x
    set x, 21               ; 1 0101: write, buffer
    in x, 5
    in y, 6
    set x, 6                ; 0 0110: the table for high halves
    in x, 5
    in osr, 8
    in x, 3                 ; 6: an ordinary byte
    push
    jmp y-- r0
    set y, 0                ; far too many bytes. Stay here until the next START
    jmp r0

.program v1                 ; page 1: is n legal? Ask for L and the check
    out x, 3
    jmp !x v1a
no: set pins, RECV          ; BAD
v1a:
    set x, 21               ; keep Y and the sum in slot 0
    in x, 5
    in null, 6
    in y, 8
    in osr, 8
    push
    set x, 7
    in x, 4
    in y, 6
    push
    pull
    out x, 1
    jmp !x no
    set x, 5
    in x, 4
    out x, 6
    in x, 6
    push                    ; E[p]
    set x, 5
    in x, 4
    out x, 6
    in x, 6
    push                    ; E[m]
    pull
    out null, 3
    set pins, V2

.program v2                 ; page 2: n * E[p] from a table, low half of everything
    set x, 1
    in x, 1
    in y, 5
    in osr, 4
    push
    set x, 5
    in x, 4
    in null, 6
    push                    ; slot 0
    out null, 4
    set x, 1
    in x, 1
    in y, 5
    in osr, 4
    push
    pull                    ; E[m]
    mov isr, osr
    pull
    out y, 8                ; n * low half + all constants
    mov osr, isr
    out null, 3
    out x, 3
d1: jmp y-- d2
d2: jmp y-- d3
d3: jmp x-- d1
    mov isr, osr
    pull
    out x, 4
d4: jmp y-- d5
d5: jmp x-- d4
    set pins, V3

.program v3                 ; page 3: high half, verdict
    out x, 4
    mov osr, y
    out y, 4
    jmp !y e0
    pull
    set pins, RECV
e0: mov y, osr
e1: jmp y-- e2
e2: jmp x-- e1
    mov osr, isr
    out x, 4
e3: jmp y-- e4
e4: jmp x-- e3
    pull
    out null, 8
    out x, 4
e5: jmp y-- e6
e6: jmp x-- e5
    mov osr, y
    out x, 4
    jmp !x e7
    set pins, RECV
e7: mov isr, null
    set x, 5
    in x, 4
    in null, 6
    push                    ; slot 0
    pull
    out null, 8
    out y, 8                ; 62 - n
    set pins, FIX1

.program fix1               ; page 4: the check of the answer
    set x, 9
    in x, 5
    in y, 5
    push
    pull
    out y, 6                ; slot of the check
    set x, 5
    in x, 4
    in y, 6
    push
    mov isr, osr
    pull
    out null, 3
    out x, 8
    mov osr, isr
    mov isr, y
    out y, 2
f1: jmp x-- f2
f2: jmp y-- f1
    out y, 6
f3: jmp x-- f4
f4: jmp x-- f5
f5: jmp x-- f6
f6: jmp x-- f7
f7: jmp y-- f3
    mov y, isr
    mov osr, x
    set pins, FIX2

.program fix2               ; page 5: the leader begins. Store the check, mark the byte after it
    set x, 1
    mov pindirs, x
    set x, 21
    in x, 5
    in y, 6
    set x, 6
    in x, 5
    in osr, 8
    in x, 3
    push
    jmp y-- h1
h1: set x, 5
    in x, 4
    in y, 6
    push
    pull
    set x, 21
    in x, 5
    in y, 6
    out null, 3
    in osr, 13
    set x, 5
    in x, 3                 ; 5: from here on the second half of the payload
    push
    set pins, LEAD

.program lead               ; page 6: mark the end, prepare the registers for page 7
    set x, 5
    in x, 4
    in null, 6
    push
    pull
    out null, 8
    out y, 8
    set x, 21
    in x, 5
    in y, 6
    set x, 2
    in x, 16                ; 2: the seal comes here
    push
    set x, 31
    mov isr, x
    push
    pull                    ; 0x017F017F: slot of byte 0, bit 22 set, bit 26 clear
    mov y, osr
    mov isr, y
    push                    ; byte 0
    set x, 8
    mov osr, x
    set x, LEADER
k1: jmp x-- k1 [7]
    set pins, SEND [LEADFINE]

.program send               ; page 7. The questions run ahead of the pulses: see REPORT.md
off:
    mov pindirs, null [31]
    out pc, 4 [4]           ; 8: another byte, 10: its second half, 11: another group
    set x, 2 [16]           ; 2: the seal
    mov pindirs, x
    set pins, SEAL
    mov isr, ~y             ; 5: first byte after the check. ISR = table row, kept
    mov x, isr              ; 6
    jmp go
    pull                    ; 8
    out pc, 3
    pull                    ; 10
    nop [21]                ; 11
shot:
    out pindirs, 2 [3]
    out x, 1
w1: nop [31]
    jmp x-- w1 [20]
    jmp off                 ; low for 59 or 112 clocks
go: in osr, 4
    push
    out null, 4
    mov isr, osr
    pull                    ; carry, groups 0 and 1
    in osr, 2
    push                    ; groups 2 and 3
    jmp y-- n1
n1: mov isr, y
    push                    ; the next byte
    out null, 2
    mov isr, x
    jmp shot

.program seal               ; page 8
    set x, SEALTIME [SEALFINE]
q1: jmp x-- q1 [15]
    mov pindirs, null
    set pins, RECV
"""
PAGES = "recv v1 v2 v3 fix1 fix2 lead send seal".split()
NAMES = dict(LEADER=27, LEADFINE=3, SEALTIME=31, SEALFINE=27)
NAMES.update({name.upper(): i for i, name in enumerate(PAGES)})

BYTE, NEXT, GROUP = 8, 10, 11       # where `out pc, 4` goes in page send


def group(v, after):
    """Seven bits: which wire, long or short, where to go after the pulse."""
    return (1 + v // 2) | v % 2 << 2 | after << 3


def tables():
    """The 1,024 words of the lower half of the store."""
    t = [0] * 1024
    t[31] = 0x017F
    for row in (0, *range(2, 18)):              # 0: before the check. m + 1: after it
        for low in range(16):
            v = low + (2 * (row - 1) + 1 if row else 0)
            t[row << 4 | low] = (v >> 4 | group(v & 3, GROUP) << 2 | group(v >> 2 & 3, NEXT) << 9)
    for high in range(16):
        for carry in range(4):
            v = (high + 8 + carry) % 16
            t[0x180 | high << 2 | carry] = group(v & 3, GROUP) | group(v >> 2, BYTE) << 7
    for n in range(1, 33):
        m, y = (n + 1) // 2, 62 - n
        p = m - 1 if n % 2 else n
        t[0x1C0 | y] = 1 | (63 - p) << 1 | (63 - m) << 7
        less = 3 * n * (n - 1) // 2 - 2 * m     # the loops take 5 more
        t[0x120 | y % 32] = (63 - m) | (less - 5) % 256 << 6
        for half in range(16):
            # n * E[p] + rest = 2 * E[m] - (sum + 5 * (n + 1)); the loops take 3 + 16 * 3 more
            rest = n * (2 * p - 128) - 5 * (n + 1) - 4 * m + 51
            t[0x200 | y % 32 << 4 | half] = (n * half + rest) % 256 | -n * half % 16 << 8
    return t


def preset(host, sm, value, register):
    """Machine sm: its register ISR or OSR = value, through its empty queue."""
    host.put(sm, value)
    host.sm_exec(sm, isa.encode_pull())
    if register != isa.SRC_OSR:
        host.sm_exec(sm, isa.encode_mov(register, 0, isa.SRC_OSR))


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    host.store_write(0, tables())
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    bus.write(R.PAD_IN_INV, 15)
    host.pin_match({0: 0, 1: 0, 2: 0, 3: 0})
    host.pin_match({0: 1, 1: 0, 2: 0, 3: 0}, second=True)
    for sm, name in enumerate(("body", "bytes", "recv", "guard")):
        host.load_program(p[name], sm)

    body = SMConfig.for_program(p["body"]).set_jmp_pin(26).set_in_pins(1).set_in_shift(False, False, 32)
    body.set_mov_status(False, 0).set_status_irq(5).set_watchdog_ticks(p["body"].public["late"], 20)
    bytes_ = SMConfig.for_program(p["bytes"]).set_in_shift(True, False, 32).set_out_shift(True, False, 32)
    bytes_.set_mov_status(False, 0).set_status_irq(4).set_tx_link()
    store = SMConfig().set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    store.set_out_pins(2, 2).set_set_pins(27, 5).set_tx_link()
    store.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    guard = SMConfig.for_program(p["guard"]).set_jmp_pin(30).set_in_pins(0).set_out_shift(True, False, 32)
    guard.set_watchdog_ticks(p["guard"].public["quiet"], 2394)

    host.sm_init(0, body, p["body"].public["hold"])
    host.sm_init(1, bytes_)
    host.sm_init(2, store)
    host.sm_init(3, guard, p["guard"].public["rest"])
    preset(host, 0, 253, isa.SRC_OSR)
    preset(host, 3, 205, isa.MOVD_ISR)
    host.look_up(2, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass
