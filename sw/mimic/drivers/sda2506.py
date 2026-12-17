"""A volatile SDA 2506-5 stand-in. The host loads an image, then stays idle.

D, PHI and CE use three successive pads. One machine answers reads,
erases bytes and programs zero bits without an interrupt or polling.
The two programs share the registers across page swaps. Store words
0..127 hold the bytes and 128..191 hold the programs. Also uses PIN_MATCH.

Use a pull-up on D. Start with CE high and PHI low. Timing assumes the
40 MHz chip clock and the held-out controller (PHI high at least 2.5 us,
low at least 5 us, CE at least 5 us from a PHI edge). Use all eight read
pulses. No total erase, nonvolatile retention or programming delay model.
Writes take effect shortly after the start pulse, during the programming
interval.
"""
from .. import regs as R
from ..host import SMConfig


SOURCE = """
; Page 4. Both shift registers shift right. Sample on falling edges,
; so the most recent 16 bits of D are CB, address, byte in ISR[31:16].
.program sda_bus
idle:
    wait 0 gpio 26         ; no longer (CE high and PHI low)
    mov osr, pins
    out null, 2
    out y, 1               ; CE
    jmp !y active
    wait 0 pin 1
    in pins, 1
    jmp idle
active:
    mov osr, isr
    out null, 16
    mov x, osr             ; keep the command
    out null, 8
    out y, 7
    mov isr, y
    push block             ; read the old byte even on a write
    out y, 1               ; CB
    pull block
    jmp !y read
    in x, 8
    in osr, 8
    in x, 16
    mov x, isr             ; {command, old byte, incoming byte}
    set pins, 5            ; the page takes 100 ticks, before PHI can rise
read:
    mov osr, !osr          ; drive D low for a zero, release for a one
    set x, 7
send:
    wait 1 pin 1
    wait 0 pin 1
    out pindirs, 1
    jmp x-- send
    wait 1 pin 2
    mov pindirs, null
    jmp idle

; Page 5. OUT PC dispatches on an old bit, 0 or 1. On page entry
; the OSR shift count is zero. In the loop it is nine, so !OSRE tells
; the entry at PC 0 apart from an old zero bit.
.program sda_program
    jmp was_zero
    in x, 1                ; old one: keep the incoming bit
    jmp advance
was_zero:
    jmp !osre start
    in null, 1             ; old zero: this bit must stay zero
advance:
    mov osr, x
    out null, 1
    mov x, osr             ; shift both bytes together
    jmp y-- bit
.wrap_target
save:
    mov osr, x             ; the command is now in X[23:8]
    out null, 16
    in null, 8             ; new byte down to ISR[23:16]
    in osr, 7              ; append the address and write flag
    in null, 3
    in y, 1                ; Y is -1 after the loop, or 1 on erase
    in null, 5
    push block
    in x, 24               ; restore the command for a write after erase
    wait 1 pin 2
    set pins, 4
bit:
    mov osr, x
    out null, 8
    out pc, 1
start:
    wait 1 pin 1
    wait 0 pin 1
    jmp pin erase          ; D high at the end of the start pulse
    set y, 7
    jmp bit
erase:
    mov isr, !null         ; replace all eight bits by ones
    mov osr, x
    out null, 8
    mov x, osr             ; same command position as after eight iterations
.wrap
"""


def programs():
    from ..asm import assemble
    return assemble(SOURCE)


class SDA2506:
    """Use between transfers. For a board, preassemble programs() and
    supply the resulting program table as progs.
    """
    def __init__(self, host, image=b"\xff" * 128, pin_d=0, sm=0, progs=None):
        if not 0 <= pin_d <= 5 or not 0 <= sm < host.n_sm:
            raise ValueError("need three adjacent bidirectional pads and one machine")
        if len(image) != 128 or any(not 0 <= b < 256 for b in image):
            raise ValueError("need a 128-byte image")
        self.host, self.sm, self.pin_d = host, sm, pin_d
        if progs is None:
            progs = programs()
        bus, write = progs["sda_bus"], progs["sda_program"]
        if len(bus.instructions) != 32 or len(write.instructions) != 32:
            raise ValueError("both programs must fill exactly one page")
        host.set_enabled(1 << sm, False)
        host.sm_set_pindirs(sm, 0, 7 << pin_d)
        host.sm_set_pins(sm, 0, 1 << pin_d)
        host.pin_match({pin_d + 1: 0, pin_d + 2: 1})
        host.bus.write(R.STORE_PTR, 0)
        for b in image:
            host.bus.write(R.STORE_DATA, b)
        for p in (bus, write):
            for word in p.instructions:
                host.bus.write(R.STORE_DATA, word)
        host.load_program(bus, sm)
        # The program page wraps at its last instruction after an erase.
        # The bus page ends in an unconditional jump, so the same wrap fits.
        c = SMConfig.for_program(write)
        c.set_in_pins(pin_d).set_jmp_pin(pin_d).set_out_pins(pin_d, 1)
        c.set_in_shift(True, False, 32).set_out_shift(True, False, 9)
        c.set_set_pins(27, 5)
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
        host.sm_init(sm, c, initial_pc=0)
        host.bus.write(R.STREAM_RX, (1 << 31) | (sm << 28) | (1 << R.STREAM_LOOK_LSB)
                       | (1 << R.STREAM_WRITES_LSB))
        host.set_enabled(1 << sm)

    def stop(self):
        """Stop with CE high and PHI low, at least 110 clocks after CE rose."""
        self.host.set_enabled(1 << self.sm, False)
        self.host.bus.write(R.STREAM_RX, 0)
        self.host.pin_match()
        self.host.sm_set_pindirs(self.sm, 0, 1 << self.pin_d)

    def image(self):
        """Read the store while the controller is idle."""
        self.host.bus.write(R.STORE_PTR, 0)
        return bytes(self.host.bus.read(R.STORE_DATA) & 255 for _ in range(128))
