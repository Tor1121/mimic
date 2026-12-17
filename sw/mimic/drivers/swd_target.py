"""A Serial Wire Debug target for testing a probe on two pins.

At least 16 chip clocks per half-period. Drive SWCLK on the pad after
SWDIO. Use an external pull-up on SWDIO. Start with 50 high bits or more
and at least one idle zero. Request and data bits travel LSB first.

No switch sequence from JTAG is needed or handled. The debug port
has a read-only ID at byte offset 0 and two writable test
words at 4 and 8. An invalid header, an access port request or an
unsupported address gets no reply and requires a new line reset. Send
each data phase to completion. A write with bad data parity leaves its
word unchanged. This is a wire fixture, with no processor or memory
access behind it.

The four machines share a CRC unit, IRQs 0..6, the lookup port and store
words 0..127. Leave them and SPI idle during a session. On a small host,
assemble programs() ahead of time and pass the result as progs.
"""
from .. import isa, regs as R
from ..host import SMConfig


# The table maps the seven bits following START to one instruction. An
# invalid request jumps back to reset. Eight ones may already be the
# first eight clocks of a new line reset, leaving only 42 to count.
_REQUEST = """
.program swd_request
public eight:
    mov osr, y
    out null, 6
    jmp count
public reset:
    mov osr, y
count:
    out x, 6
more:
    wait 0 pin 1
    wait 1 pin 1
    jmp pin high
    jmp reset
high:
    jmp x-- more
    wait 0 pin 0
.wrap_target
idle:
    wait 0 pin 1
    wait 1 pin 1
    jmp pin start
    jmp idle
start:
    set x, 6
get:
    wait 0 pin 1
    wait 1 pin 1
    in pins, 1
    jmp x-- get
    in null, 25
    mov osr, isr
    out null, 1
    out x, 1
    irq clear 4
    jmp !x lookup
    irq set 4
lookup:
    push
    pull
    out exec, 16
    irq set 5
    wait 1 irq 0
.wrap
"""

# Machine 3 owns the ACK and ID. After the ACK of a test-word access
# it leaves SWDIO enabled and hands it over on the following falling edge.
_ACK = """
.program swd_ack
.side_set 1 opt pindirs
.wrap_target
again:
    wait 1 irq 5
    set x, 1
    mov osr, x
    set x, 2
    wait 0 pin 1
    wait 1 pin 1
ack:
    wait 0 pin 1
    out pins, 1 side 1
    wait 1 pin 1
    jmp x-- ack
    jmp pin idcode
    wait 0 pin 1
    irq set 6
    jmp again
idcode:
    irq clear 3
    mov osr, y
    set x, 31
    set pins, 1
bit:
    wait 0 pin 1
    out pins, 1
    wait 1 pin 1
    jmp x-- bit
    set pins, 3
    wait 0 pin 1
    out pins, 1
    wait 1 pin 1
    wait 0 pin 1
    wait 1 pin 1 side 0
    set pins, 0
    irq set 0
.wrap
"""

# The register lives in Y. CRC-1 supplies even parity in either direction.
# Save all 32 bits before shifting in the parity bit. Commit only on zero.
_WORD = """
.program swd_word_{sm}
.side_set 1 opt pindirs
.wrap_target
    wait 1 irq {sm}
    wait 1 irq 6
    set pins, 1
    mov x, status
    jmp !x write
    mov osr, y
    set x, 31
send:
    wait 0 pin 1
    out pins, 1
    wait 1 pin 1
    jmp x-- send
    set pins, 3
    wait 0 pin 1
    out pins, 1
    wait 1 pin 1
    wait 0 pin 1
    wait 1 pin 1 side 0
done:
    set pins, 0
    irq set 0
.wrap
write:
    wait 1 pin 1 side 0
    set x, 31
receive:
    wait 0 pin 1
    wait 1 pin 1
    in pins, 1
    jmp x-- receive
    mov osr, isr
    wait 0 pin 1
    wait 1 pin 1
    in pins, 1
    jmp pin done
    mov y, osr
    jmp done
"""


def programs():
    from ..asm import assemble
    return assemble(_REQUEST + _ACK + _WORD.format(sm=1) + _WORD.format(sm=2))


def _requests(p):
    table = [isa.encode_jmp(isa.JMP_ALWAYS, p.public["reset"])] * 128
    table[-1] = isa.encode_jmp(isa.JMP_ALWAYS, p.public["eight"])
    for word in range(3):
        for read in (0, 1):
            if word == 0 and not read:
                continue
            header = (word << 2) | (read << 1)
            parity = bin(header).count("1") & 1
            table[header | (parity << 4) | 64] = isa.encode_irq(False, False, word or 3)
    return table


class SwdTarget:
    def __init__(self, host, data=4, idcode=0x0BC12477, progs=None):
        if not 0 <= data < R.N_OE or not 0 <= idcode < (1 << 32):
            raise ValueError("need a bidirectional data pad and a 32-bit ID")
        if progs is None:
            progs = programs()
        self.host, self.data = host, data
        host.set_enabled(15, False)
        bus = host.bus
        bus.write(R.STREAM_RX, 0)
        bus.write(R.STORE_PTR, 0)
        request = progs["swd_request"]
        for entry in _requests(request):
            bus.write(R.STORE_DATA, entry)
        bus.write(R.IRQ, 0x7F)
        host.crc_config(0, 1, 1)
        for sm, name in enumerate(("swd_request", "swd_word_1", "swd_word_2", "swd_ack")):
            p = progs[name]
            host.load_program(p, sm)
            cfg = SMConfig.for_program(p).set_in_pins(data)
            cfg.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
            if sm == 0:
                cfg.set_jmp_pin(data)
                value = 49 | (41 << 6)
            else:
                cfg.set_out_pins(data, 1).set_sideset_pins(data)
                cfg.set_set_pins(R.VPIN_CRC_LSB, 3).set_crc()
                cfg.set_jmp_pin(R.VPIN_IRQ_LSB + 3 if sm == 3 else R.VPIN_CRC_BIT)
                cfg.set_mov_status(False, 0).set_status_irq(4)
                value = idcode if sm == 3 else 0
            host.sm_init(sm, cfg, request.public["reset"] if sm == 0 else 0)
            host.put(sm, value)
            host.sm_exec(sm, isa.encode_pull())
            host.sm_exec(sm, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR))
        host.sm_set_pindirs(0, 0, 3 << data)
        bus.write(R.STREAM_RX, (1 << 31) | (1 << R.STREAM_LOOK_LSB))
        host.enable_in_sync(15)

    def stop(self):
        """Release the data pin and lookup port between transactions."""
        self.host.set_enabled(15, False)
        self.host.bus.write(R.STREAM_RX, 0)
        self.host.bus.write(R.IRQ, 0x7F)
        self.host.sm_set_pindirs(0, 0, 1 << self.data)
