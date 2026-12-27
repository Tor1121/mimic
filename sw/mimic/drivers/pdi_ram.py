"""An AVR PDI memory on two pins. The host can leave after setup.

Accept LDS and STS with two address bytes and one data byte (0x04 and
0x44), low address byte first. The low ten address bits select a byte.
The sender supplies a start bit, eight bits LSB first, even parity and
two stops. A parity error in any character suppresses the operation.
Use complete instructions. No BREAK, timeout or other instruction sizes.
The data wire needs a keeper. The clock input follows it on the next pad.
Tested through 4 MHz at 40 MHz, with at least five clocks per half bit.
Start with both lines high. The image initializes the first 1..1024
bytes. Write any remaining location before the first read of it.

Uses machines 0 and 1, the CRC unit, IRQs 4 and 5 and one entire store bank.
Keep other clients of the store and the SPI port idle until stop().
"""
from .. import isa, regs as R
from ..host import SMConfig


SOURCE = """
; Machine 0 receives one character per request from machine 1. Y is
; the number of characters left after the opcode. With the data latch
; low, a change of direction alone will produce the outbound start.
.program pdi_char
.side_set 3 opt
.wrap_target
    wait 1 pin 0 side 0
    wait 1 irq 4
    set pins, 0
    wait 0 pin 0
    wait 1 pin 1
    set x, 8 side 1
bit:
    wait 0 pin 1
    wait 1 pin 1
    in pins, 1
    jmp x-- bit
    mov osr, !null
    in osr, 23                 ; append ones, including both stop bits
    jmp pin even               ; CRC-1 checks the nine single-bit shifts
    irq set 5
even:
    jmp !y opcode
    jmp y-- send
opcode:
    mov osr, isr
    out x, 6
    set y, 4
    jmp x!=y bad
    jmp count
bad:
    irq set 5
count:
    out y, 1                   ; STS has bit six set
    mov isr, y                 ; send only the read/write bit for an opcode
    out x, 1
    jmp !x length
    irq set 5
length:
    jmp !y load
    set y, 3
    jmp send
load:
    set y, 2
send:
    push
.wrap

; Link words and lookup replies share the TX queue. Only request
; another character when the store cannot be returning a value.
.program pdi_memory
.side_set 1 opt pindirs
.wrap_target
command:
    irq clear 5 side 0
    irq set 4
    pull
    mov x, osr
    mov isr, x
    irq set 4
    pull
    out y, 8
    irq set 4
    pull
    in osr, 2
    in y, 8
    jmp !x commit
    irq set 4
    pull
    in osr, 16                 ; shift the write bit up to bit 26
commit:
    jmp pin command               ; ignore a bad opcode or parity
    push
    jmp x-- command
    pull
    set x, 3
guard:
    wait 0 pin 1
    wait 1 pin 1
    jmp x-- guard
    wait 0 pin 1
    set x, 10 side 1
reply:
    wait 1 pin 1
    wait 0 pin 1
    out pins, 1
    jmp x-- reply
    wait 1 pin 1
    wait 0 pin 1
.wrap
"""


def programs():
    from ..asm import assemble
    return assemble(SOURCE)


class PdiRam:
    def __init__(self, host, image, data=0, progs=None):
        if not 0 <= data <= 6 or not 1 <= len(image) <= 1024 or any(not 0 <= b <= 255 for b in image):
            raise ValueError("need adjacent bidirectional pads and 1..1024 bytes")
        if progs is None:
            progs = programs()
        self.host, self.data, self.size = host, data, len(image)
        host.set_enabled(3, False)
        bus = host.bus
        bus.write(R.STORE_PTR, 0)
        for b in image:
            bus.write(R.STORE_DATA, b | ((bin(b).count("1") & 1) << 8) | (3 << 9))
        bus.write(R.IRQ, 0x30)
        host.crc_config(0, 1, 1)
        p = progs["pdi_char"]
        host.load_program(p, 0)
        c = SMConfig.for_program(p).set_in_pins(data).set_set_pins(data, 1)
        c.set_sideset_pins(R.VPIN_CRC_LSB).set_crc().set_jmp_pin(R.VPIN_CRC_OK)
        c.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
        host.sm_init(0, c)
        host.sm_exec(0, isa.encode_set(isa.SET_Y, 0))
        p = progs["pdi_memory"]
        host.load_program(p, 1)
        c = SMConfig.for_program(p).set_in_pins(data).set_out_pins(data, 1)
        c.set_sideset_pins(data).set_jmp_pin(R.VPIN_IRQ_LSB + 5).set_tx_link()
        c.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        host.sm_init(1, c)
        host.sm_set_pindirs(1, 0, 3 << data)
        bus.write(R.STREAM_RX, (1 << 31) | (1 << 28) | (1 << R.STREAM_LOOK_LSB)
                  | (1 << R.STREAM_WRITES_LSB))
        host.enable_in_sync(3)

    def stop(self):
        """Stop after the last stop bit, with both lines idle high."""
        self.host.set_enabled(3, False)
        self.host.bus.write(R.STREAM_RX, 0)
        self.host.bus.write(R.IRQ, 0x30)
        self.host.sm_set_pindirs(1, 0, 1 << self.data)

    def image(self):
        """Read the initialized part of the image after stop()."""
        self.host.bus.write(R.STORE_PTR, 0)
        return bytes(self.host.bus.read(R.STORE_DATA) & 255 for _ in range(self.size))
