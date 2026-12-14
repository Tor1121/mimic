"""An I2C target whose answers change when written, with no host service.

    memory = I2CMemory(host, sda=2, address=0x50, image=bytes(range(256)))
    # A controller at 400 kHz can now read and write the 256 bytes.
    ...
    memory.stop()
    contents = memory.image()

The first byte of a write selects the location. Later bytes write there
and advance. Reads also advance, including the last byte before a NACK.
The pointer wraps from 255 to 0 and survives STOP and repeated START.
A RAM, so there is no programming delay or nonvolatile storage.

Uses all four machines and flags 2..7. Leave the host and other store
clients idle during transfers. The target does not stretch the clock.
Tested with SCL high and low for at least 40 chip clocks each.
"""
from .. import isa
from .. import regs as R
from ..host import SMConfig


SOURCE = """
; A START wakes the address machine (4) and cancels any partial byte
; (3). It can arrive after any number of earlier writes, with or without
; a STOP between them.
.program ram_start
.wrap_target
    wait 0 pin 0
    jmp pin seen
rise:
    wait 1 pin 0
.wrap
seen:
    irq set 3
    irq set 4
    jmp rise

; Y holds our write address. Flag 6 means a read. Flag 7 distinguishes
; the pointer byte from a byte to be written to memory.
.program ram_address
.wrap_target
public idle:
    wait 1 irq 4
restart:
    irq clear 4
    wait 0 pin 1
    mov isr, null
    set x, 7
addr:
    wait 1 pin 1
    in pins, 1
    wait 0 pin 1
    jmp pin restart
    jmp x-- addr
    mov x, isr
    jmp x!=y check_read
    irq clear 6
    irq set 7
    jmp ack
check_read:
    jmp x-- less
less:
    jmp x!=y idle
    irq set 6
ack:
    irq clear 3
    set pindirs, 1
    wait 1 pin 1
    wait 0 pin 1
    set pindirs, 0
    irq set 2
.wrap

; One turn for each byte after the address. Watch SCL independently
; while the data machine looks up, shifts or writes. On a read let
; the controller supply the ACK. On a write ACK the byte ourselves.
.program ram_clock
.wrap_target
public idle:
    wait 1 irq 2
again:
    irq set 5
    set x, 7
bit:
    wait 1 pin 1
    wait 0 pin 1
    jmp pin idle
    jmp x-- bit
    mov x, status
    jmp !x ack
    set pindirs, 0          ; release SDA after the last data bit
    wait 1 pin 1
    mov osr, pins
    out x, 1
    jmp !x more
    jmp idle
more:
    wait 0 pin 1
    jmp again
ack:
    set pindirs, 1
    wait 1 pin 1
    wait 0 pin 1
    set pindirs, 0
    irq clear 7
    jmp again
.wrap

; Y is the complement of the pointer. Its low eight bits select one
; store word per byte. Decrementing Y increments the address, even
; over the wrap. A write request is (1 << 26) | (index << 16) | byte.
.program ram_data
    jmp write
    mov isr, null
    in y, 8
    push block
    pull block
    mov osr, !osr
    out null, 24            ; low byte at the top, MSB first
    set x, 7
send:
    out pindirs, 1
    wait 1 pin 1
    wait 0 pin 1
    jmp x-- send
.wrap_target
    jmp y-- idle            ; also reached when a write wraps here
public idle:
    wait 1 irq 5
    mov osr, pins
public select:
    out null, 9             ; shift flag 6 to the left end, adjusted for SDA
    out pc, 1               ; 0 writes, 1 reads
write:
    set x, 4
    mov isr, x
    in y, 8
    in null, 8
    set x, 7
take:
    wait 1 pin 1
    in pins, 1
    wait 0 pin 1
    jmp pin idle            ; another START
    jmp x-- take
    mov x, status           ; flag 7
    jmp !x save
    mov y, !isr             ; pointer
    jmp idle
save:
    push block
.wrap
"""


def programs():
    from ..asm import assemble
    return assemble(SOURCE)


class I2CMemory:
    """The wires need pull-ups. SCL is the pad after SDA. For a board,
    preassemble programs() and pass the resulting program table.
    """
    def __init__(self, host, sda, address, image=bytes(256), progs=None):
        if not 0 <= sda < 7 or not 0 <= address < 128:
            raise ValueError("need two bidirectional pads and a seven-bit address")
        if len(image) != 256 or host.n_sm != 4:
            raise ValueError("need a 256-byte image and four machines")
        self.host = host
        if progs is None:
            progs = programs()
        host.set_enabled(15, False)
        data = bytes(image)
        host.bus.write(R.STORE_PTR, 0)
        for i in range(255, -1, -1):
            host.bus.write(R.STORE_DATA, data[i])
        for sm, name in enumerate(("ram_start", "ram_address", "ram_clock", "ram_data")):
            p = progs[name]
            words = list(p.instructions)
            if sm == 3:
                words[p.public["select"]] = isa.encode_out(isa.OUT_NULL, 31 - (R.VPIN_IRQ_LSB + 6 - sda))
            host.load_program(words, sm)
            c = SMConfig.for_program(p).set_in_pins(sda)
            c.set_out_pins(sda, 1).set_set_pins(sda, 1)
            c.set_in_shift(False, False, 32).set_out_shift(sm != 3, False, 32)
            c.set_jmp_pin(sda + 1 if sm == 0 else R.VPIN_IRQ_LSB + (4 if sm == 1 else 3))
            if sm >= 2:
                c.set_mov_status(False, 0).set_status_irq(6 if sm == 2 else 7)
            host.sm_init(sm, c, initial_pc=p.public.get("idle", p.wrap_target))
        host.put(1, address << 1)
        host.sm_exec(1, isa.encode_pull())
        host.sm_exec(1, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR))
        host.sm_exec(3, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_INVERT, isa.SRC_NULL))
        host.sm_set_pindirs(0, 0, 3 << sda)
        host.sm_set_pins(0, 0, 3 << sda)
        host.bus.write(R.IRQ, 0xFC)
        host.bus.write(R.STREAM_RX, (1 << 31) | (3 << 28) | (1 << R.STREAM_LOOK_LSB)
                       | (1 << R.STREAM_WRITES_LSB))
        host.set_enabled(15)

    def stop(self):
        """Stop between transfers and leave the contents in the store."""
        self.host.set_enabled(15, False)
        self.host.bus.write(R.STREAM_RX, 0)

    def image(self):
        """Read out the memory while the controller is idle."""
        self.host.bus.write(R.STORE_PTR, 0)
        data = [self.host.bus.read(R.STORE_DATA) for _ in range(256)]
        data.reverse()
        return bytes(data)
