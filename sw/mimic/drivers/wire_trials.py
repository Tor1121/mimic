"""Small digital profiles. One machine per example, using pads from zero."""
from ..asm import assemble_one
from ..host import SMConfig


def start(host, source, *, levels=0, outputs=1, width=1, control=0, input_pin=0, words=()):
    p = assemble_one(source)
    host.load_program(p, 0)
    c = SMConfig.for_program(p)
    c.set_set_pins(control, width - control).set_out_pins(0, 1).set_in_pins(input_pin)
    c.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    host.sm_init(0, c)
    host.sm_set_pins(0, levels, (1 << width) - 1)
    host.sm_set_pindirs(0, outputs, (1 << width) - 1)
    for word in words:
        host.put(0, word)
    host.set_enabled(1)


def dshot(host, throttle, telemetry=False):
    """DShot300 at 24 MHz. Sixteen equal cells with a low idle."""
    if not 48 <= throttle <= 2047:
        raise ValueError("expected a throttle value")
    data = throttle * 2 + int(telemetry)
    check = (data ^ data >> 4 ^ data >> 8) & 15
    start(host, """
.program dshot300
    pull
    set y, 15
bit:
    out x, 1
    set pins, 1 [28]
    jmp !x short_mark
    nop [29]
    set pins, 0 [16]
    jmp advance
short_mark:
    set pins, 0 [15]
    nop [31]
advance:
    jmp y-- bit
""", words=[(data << 4 | check) << 16])


def dcc(host, pulse_pair, address, step, forward=True):
    """NMRA 28-step baseline, one tick per microsecond, before the bridge."""
    from .pulse_pair import PulseTx
    if not 1 <= address <= 127 or not 1 <= step <= 28:
        raise ValueError("invalid short address or speed")
    speed = step + 3
    instruction = 0x40 | int(forward) << 5 | (speed & 1) << 4 | speed >> 1
    tx = PulseTx(host, 0, pulse_pair, 0, 1e6)
    bits = [1] * 14
    for byte in (address, instruction, address ^ instruction):
        bits.append(0)
        bits.extend((byte >> k) & 1 for k in reversed(range(8)))
    for bit in bits + [1, 1]:
        half = 58 if bit else 100
        tx.pulse(half, half * 2)


def grayscale(host, levels):
    """TLC5940 at 8 MHz. SIN, SCLK, XLAT, BLANK, GSCLK. VPRG low."""
    if len(levels) != 16 or any(not 0 <= v <= 4095 for v in levels):
        raise ValueError("need sixteen 12-bit channels")
    start(host, """
.program grayscale
    set y, 15
channel:
    pull
    set x, 11
bit:
    out pins, 1
    set pins, 5
    set pins, 4
    jmp x-- bit
    jmp y-- channel
    set pins, 6
    set pins, 4
    pull
    mov x, osr
    set pins, 0
tick:
    set pins, 8
    set pins, 0
    jmp x-- tick
    set pins, 4
""", width=5, control=1, outputs=31, levels=8)
    for value in reversed(levels):
        host.put_blocking(0, value << 20)
    host.put_blocking(0, 4095)


def microphone(host):
    """32 MHz. Clock on pad 0, sample pad 1 late in the high phase."""
    start(host, """
.program pdm
    set x, 31
sample:
    set pins, 1 [6]
    in pins, 1
    set pins, 0 [6]
    jmp x-- sample
    push
done:
    jmp done
""", input_pin=1)
    return host.get_blocking(0)


def parallel_load(host):
    """8 MHz. SH/LD, clock inhibit, clock, QH. Sample before shifting."""
    start(host, """
.program chain
    set pins, 6 [4]
    set pins, 7 [3]
    set pins, 5 [3]
    set x, 7
bit:
    set pins, 1 [3]
    in pins, 1
    set pins, 5 [3]
    jmp x-- bit
    set pins, 7
    push
done:
    jmp done
""", levels=7, outputs=7, width=3, input_pin=3)
    return host.get_blocking(0)


def broadcast_reset(host):
    """I3C Basic RSTDAA, 16 MHz core, pure bus with a responding target.
    SDA/SCL. Open drain for the arbitrated header. SCL stays push-pull.
    """
    command = 6
    parity = 1 ^ (command.bit_count() & 1)
    start(host, """
.program broadcast
    pull
    out pindirs, 1 [7]       ; START
    set x, 7
header:
    set pins, 0 [6]
    out pindirs, 1 [5]
    set pins, 1 [7]
    jmp x-- header
    set pins, 0 [1]
    out pindirs, 1 [6]       ; release SDA for ACK
    set pins, 1 [7]
    in pins, 1
    set pins, 0 [3]
    push
    out pindirs, 1           ; controller drives data and parity
    set x, 8
ccc:
    out pins, 1 [4]
    set pins, 1 [6]
    set pins, 0 [1]
    jmp x-- ccc
    out pins, 1 [4]
    set pins, 1 [5]
    out pins, 1 [5]          ; STOP
    out pindirs, 1
done:
    jmp done
""", width=2, control=1, levels=2, outputs=2,
          words=[1 << 31 | (0xfc ^ 255) << 23 | 1 << 21 | (command * 2 + parity) << 12 | 1 << 10])
    return host.get_blocking(0) & 1


def biss_encoder(host, position):
    """40 MHz core, 1 MHz MA on pad 1. SLO on pad 0, 18-bit profile."""
    if not 0 <= position < 1 << 18:
        raise ValueError("need an 18-bit position")
    data = position << 2 | 3
    crc = 0
    for bit in reversed(range(20)):
        feedback = (crc >> 5) ^ (data >> bit & 1)
        crc = (crc << 1 & 63) ^ (3 if feedback else 0)
    frame = 1 << 27 | data << 6 | (crc ^ 63)
    start(host, """
.program encoder
    pull
    wait 0 pin 0
    wait 1 pin 0
    wait 0 pin 0
    wait 1 pin 0
    set pins, 0
    set x, 5
busy:
    wait 0 pin 0
    wait 1 pin 0
    jmp x-- busy
    set x, 27
bit:
    wait 0 pin 0
    wait 1 pin 0
    out pins, 1
    jmp x-- bit
    wait 0 pin 0
    wait 1 pin 0
    set pins, 0
    set x, 4
timeout:
    jmp x-- timeout [31]
    set pins, 1
""", levels=1, input_pin=1, words=[frame << 4])
