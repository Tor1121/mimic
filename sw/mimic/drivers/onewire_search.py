"""The optional 1-Wire programs for discovery. For use on a board,
add these programs to the program table when assembling on the host.
"""

SOURCE = """
; The three machines tick once a microsecond. A WAIT for a rising edge
; stalled 256 ticks means a reset. Use JMP PIN to wait for a slot so
; that a master can pause with the wire high as long as it likes.

.program rom_command
public reset:
    irq clear 4
    wait 1 pin 0
    mov isr, null   [30]
    set pindirs, 1  [29]    ; 32 us to presence, 120 us low
    nop             [29]
    nop             [29]
    nop             [29]
    set pindirs, 0
    set x, 7
bit:
    wait 1 pin 0
slot:
    jmp pin slot
    nop             [25]
    in pins, 1
    jmp x-- bit
    mov x, isr
    mov y, osr              ; READ ROM, 0x33 in the high byte
    jmp x!=y other
    irq set 4
    jmp report
other:
    set y, 15
    mov y, ::y              ; SEARCH ROM, 0xf0 in the high byte
    jmp x!=y report
    irq set 5
report:
    push noblock
.wrap_target
public watch:
    jmp pin watch
    wait 1 pin 0
.wrap

; At the end of READ ROM the last command bit is low. A master can
; leave just one microsecond high before a one-microsecond read strobe.
; Watch the line again on the tick immediately after WAIT sees it rise.
.program rom_read
.wrap_target
public idle:
    wait 1 irq 4
    mov osr, x
lo:
    wait 1 pin 0
start_lo:
    jmp pin start_lo
    out pindirs, 1   [29]
    set pindirs, 0
    jmp !osre lo
    mov osr, y
hi:
    wait 1 pin 0
start_hi:
    jmp pin start_hi
    out pindirs, 1   [29]
    set pindirs, 0
    jmp !osre hi
.wrap

; Keep both halves of the code across resets. Y holds bits 0..31,
; ISR holds bits 32..63. STATUS is all ones in the second half.
; Every triple of slots sends the bit, sends its complement and
; listens to the master's choice. A mismatch ends this search.
.program rom_search
.wrap_target
public idle:
    wait 1 irq 5
    irq clear 6
    mov osr, y
again:
    out x, 1
    wait 1 pin 0
first:
    jmp pin first
    mov pindirs, !x [29]
    set pindirs, 0
    wait 1 pin 0
second:
    jmp pin second
    mov pindirs, x  [29]
    set pindirs, 0
    wait 1 pin 0
choice:
    jmp pin choice
    nop             [25]
    jmp pin chose_one
    jmp !x match
    jmp idle
chose_one:
    jmp !x idle
match:
    jmp !osre again
    mov x, status
    jmp !x upper
    jmp idle
upper:
    irq set 6
    mov osr, isr
    jmp again
.wrap
"""


def programs():
    from ..asm import assemble
    return assemble(SOURCE)


def configure(dev, host, sm, progs, pin, clk_hz, search=True, alarm=False):
    from .. import isa, regs as R
    from ..host import SMConfig
    from .onewire_device import GO, READ_ROM

    if "rom_read" not in progs or (search and "rom_search" not in progs):
        progs = dict(programs(), **progs)

    def load(machine, name):
        program = progs[name]
        host.load_program(program, machine)
        cfg = SMConfig.for_program(program)
        cfg.set_jmp_pin(pin).set_set_pins(pin, 1).set_clkdiv(clk_hz * 1e-6)
        return program, cfg

    discovery = "rom_discovery" in progs
    p, c = load(sm, "rom_discovery" if discovery else "rom_command")
    if discovery:
        pc = p.public["alarm"]
        if search:
            dev._alarm = pc, p.instructions[pc]
            dev.set_alarm(alarm)
        else:
            for label in ("search", "alarm"):
                host.load_program([isa.NOP], sm, offset=p.public[label])
    c.set_in_pins(pin).set_in_shift(True, False, 32).set_watchdog(p.public["reset"], 8)
    host.sm_init(sm, c, initial_pc=p.public["watch"])
    host.put(sm, READ_ROM << 24)
    host.sm_exec(sm, isa.encode_pull())

    p, c = load(sm + 1, "rom_read")
    c.set_in_pins(pin).set_out_pins(pin, 1).set_out_shift(True, False, 32)
    c.set_watchdog(p.public["idle"], 8)
    host.sm_init(sm + 1, c)
    low = int.from_bytes(dev.rom[:4], "little")
    high = int.from_bytes(dev.rom[4:], "little")
    dev._load(sm + 1, "x", low ^ 0xFFFFFFFF)
    dev._load(sm + 1, "y", high ^ 0xFFFFFFFF)

    if not search:
        host.bus.write(R.IRQ, 1 << GO)
        host.set_enabled(3 << sm)
        return

    p, c = load(sm + 2, "rom_search")
    c.set_in_pins(pin).set_out_pins(pin, 1).set_out_shift(True, False, 32)
    c.set_mov_status(False, 0).set_status_irq(6).set_watchdog(p.public["idle"], 8)
    host.sm_init(sm + 2, c)
    dev._load(sm + 2, "y", low)
    dev._load(sm + 2, "isr", high)
    host.bus.write(R.IRQ, 7 << GO)
    host.set_enabled(7 << sm)
