"""Practice Ridge. Four wires, an answer 0.65 to 2.4 us after the request, and a check
that multiplies. The chip judges the frame, makes bytes and sends every change. The host
reads each byte while the next one is still on the wires and answers the moment the last
mask of the request appears.

Not checked here: groups and separators that are too short, and the receipt."""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

SOURCE = """
.program frame              ; machine 0: leader, end, and only after a real pause
.define D 3
public ignore:              ; the timeout leads here too
    wait 1 irq 4            ; the first change after a pause
    irq clear 5
    mov isr, null
    set x, 14
a:  jmp x-- a [7]
    nop [1]
    in pins, 4
    mov x, isr
    jmp x!=y ignore         ; only D may be low (Y = 8)
    wait 0 gpio D           ; before the timeout
    irq set 7
body:
    jmp pin both
    mov x, status           ; a new frame has begun?
    jmp !x body
    jmp ignore
both:
    mov isr, null [2]
    in pins, 1
    mov x, isr
    jmp !x closing
er: jmp pin er              ; an erasure
    jmp body
closing:
    set x, 9
b:  jmp x-- b [7]
    jmp pin c
    jmp ignore
c:  wait 0 gpio D
    wait 1 irq 5            ; the bytes were whole
    irq set 6

.program bytes              ; machine 1: JMP PIN is "C and D low"
start:
    irq clear 7
    mov isr, null
    set pins, 3 [23]        ; tells the host: forget what you have
    set pins, 1
byte:
    wait 1 pin 2 [6]
    jmp pin first
    in pins, 2
    wait 1 pin 3 [6]
    jmp pin erase
    in pins, 2
    wait 1 pin 2 [6]
    jmp pin erase
    in pins, 2
    wait 1 pin 3 [6]
    jmp pin erase
    in pins, 2 [31]
    jmp byte [9]
first:                      ; the end, or an erasure of nothing
    in pins, 1
    mov x, isr
    jmp !x good
dead:
    mov x, status
    jmp !x dead
    jmp start
good:
    irq set 5
    set pins, 2             ; tells the host: that was the last byte
public late:                ; a group took too long
    mov x, status
    jmp pin erase
    jmp !x late
    jmp start
erase:
    mov isr, null
e:  jmp pin e
    jmp byte

.program pause              ; machine 3: input 30 is "all wires high"
again:
    wait 1 gpio 30
    wait 0 gpio 30          ; the timeout leaves from here
    jmp again
public timeout:
    jmp pin quiet
    jmp again
quiet:
    wait 0 gpio 30
    irq set 4

.program answer             ; machine 2, a tick is three clocks
.side_set 2 pindirs
again:
    wait 1 irq 6        side 0
    nop                 side 0 [7]
    nop                 side 0 [7]
    set x, 4            side 0
    pull block          side 0      ; how many bytes less one, 0 for silence
    out y, 8            side 0
    jmp !y again        side 0
    set pindirs, 1      side 0 [6]
l:  jmp x-- l           side 0 [7]
    set pindirs, 0      side 0 [7]
more:
    pull block          side 0 [3]
    out pindirs, 2      side 1 [5]
    out pindirs, 2      side 2 [5]
    out pindirs, 2      side 1 [5]
    out pindirs, 2      side 2 [5]
    set pindirs, 3      side 0 [6]
    jmp y-- more        side 0
    nop                 side 0 [3]
    set pindirs, 1      side 1 [7]
    nop                 side 1 [7]
    nop                 side 1 [7]
    nop                 side 1 [7]
    nop                 side 1 [1]
    set pindirs, 0      side 0
"""


def setup(sim):
    host, bus = sim.host, sim.bus
    p = assemble(SOURCE)
    for sm, name in enumerate(("frame", "bytes", "answer", "pause")):
        host.load_program(p[name], sm)
    bus.write(R.PAD_IN_INV, 0xF)                    # 1 is a wire pulled low
    host.pin_match({2: 1, 3: 1})
    host.pin_match({0: 0, 1: 0, 2: 0, 3: 0}, second=True)
    frame = SMConfig.for_program(p["frame"]).set_in_pins(0).set_jmp_pin(26).set_in_shift(False, False, 32)
    frame.set_status_irq(4).set_watchdog_ticks(p["frame"].symbols["ignore"], 25)
    data = SMConfig.for_program(p["bytes"]).set_in_pins(0).set_jmp_pin(26).set_set_pins(12, 2)
    data.set_in_shift(True, True, 8).set_fifo_join("rx").set_host_width(8, rx_top=True)
    data.set_status_irq(7).set_watchdog_ticks(p["bytes"].symbols["late"], 14)
    answer = SMConfig.for_program(p["answer"]).set_out_pins(0, 2).set_set_pins(0, 2).set_sideset_pins(2)
    answer.set_clkdiv(3).set_out_shift(True, False, 32).set_fifo_join("tx").set_host_width(8)
    pause = SMConfig.for_program(p["pause"]).set_jmp_pin(30)
    pause.set_watchdog_ticks(p["pause"].symbols["timeout"], 300)
    host.sm_init(0, frame)
    host.sm_exec(0, isa.encode_set(isa.SET_Y, 8))
    host.sm_init(1, data, p["bytes"].symbols["late"])
    host.sm_init(2, answer)
    host.sm_init(3, pause)
    bus.write(R.INTE, 1 << 1)                       # the interrupt pin: a byte is waiting
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def coded(x, d):
    c = 11 + 29 * d
    for j, b in enumerate(x):
        c = (5 * c + (j + 1) * b + 13) % 251
    return [*x, c]


def folded(data):           # each pair of bits is written with the number of its byte
    return [b ^ (j % 4) * 0x55 for j, b in enumerate(data)]


def serve(sim):
    host, state, got, decided = sim.host, 19, [], True
    txf = R.sm_reg(2, R.SM_TXF)
    while True:
        sim.run(1)
        flags = sim.out[-1] >> 12 & 3               # two output pads, wired to the host
        if flags == 3:
            got, decided = [], False
        elif host_pin(sim):
            # 120 clocks. A byte takes 104 to 126, so the host falls behind in a long
            # request that is sent fast, and is then too late with its answer.
            got.append(host.get(1))
        elif flags == 2 and not decided:
            decided, data = True, folded(got)
            if not 2 <= len(data) <= 33 or coded(data[:-1], 0) != data:
                host.put(2, 0)
                continue
            y = []
            for i, b in enumerate(data[:-1]):
                y.append((b + state & 255) ^ i)
                state = (3 * state + b + 1) % 251
            send = folded(coded(y, 1))
            send.insert(0, len(send) - 1)
            host.bus.write_stream(txf, send[:8])
            send = send[8:]
            while send:
                n = 8 - host.tx_level(2)
                if n:
                    host.bus.write_stream(txf, send[:n])
                    send = send[n:]


def host_pin(sim):
    """The interrupt pin: a byte is waiting."""
    return sim.model.host_irq()
