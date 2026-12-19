"""One transaction on SM0 per call, with peers already powered and ready.

See flow/reports/protocol-candidates-2026-12-19.md for the wire profiles.
Clock rates below refer to the chip clock. Use a fresh or reset chip.
"""
from ..asm import assemble_one
from ..host import SMConfig
from .wire_trials import start


def easyscale(host, brightness):
    """TPS61165 in EasyScale mode. CTRL on 0 at 1 MHz, no ACK."""
    if not 0 <= brightness < 32:
        raise ValueError("expected five brightness bits")
    start(host, """
.program easyscale
    pull
    set x, 7
bit:
    out y, 1
    set pins, 0 [4]
    jmp !y send_zero
    set pins, 1 [18]
    jmp advance
send_zero:
    nop [13]
    set pins, 1 [3]
advance:
    jmp x-- bit
    set pins, 0 [7]
    set pins, 1 [7]
""", levels=1, words=[0x72 << 24, brightness << 24])


def easyset(host, out0, out1, out2):
    """TLC5973 SDI on 0 at 8 MHz. A second rising edge denotes a one."""
    if any(not 0 <= value < 4096 for value in (out0, out1, out2)):
        raise ValueError("expected 12-bit grayscale codes")
    start(host, """
.program easyset
    pull
    set x, 23
bit:
    set pins, 1 [1]
    set pins, 0 [1]
    out pins, 1 [1]
    set pins, 0 [8]
    jmp x-- bit
""", words=[0x3aa00000 | out0 << 8, out1 << 20 | out2 << 8])


def hdq_write(host, address, value):
    """bq27000 at 1 MHz. External pull-up on pad 0, break then write."""
    if not 0 <= address < 128 or not 0 <= value < 256:
        raise ValueError("expected a seven-bit address and a byte")
    bits = f"{value:08b}1{address:07b}"
    start(host, """
.program hdq
    pull
    set pindirs, 1
    set x, 6
brk:
    jmp x-- brk [31]
    set pindirs, 0 [31]
    set x, 15 [19]
bit:
    out y, 1
    set pindirs, 1 [30]
    jmp !y send_zero
    set pindirs, 0 [31]
    jmp rest [31]
send_zero:
    nop [31]
    nop [31]
rest:
    set pindirs, 0 [31]
    nop [31]
    nop [31]
    jmp x-- bit [7]
""", outputs=0, words=[int(bits[::-1], 2) << 16])


def _bus(host, code, *, drive, idle=0, control=(0, 1), data=(0, 1),
         sense=0, branch=0, words=(), autopull=False):
    """Separate SET control lines and OUT data. Pads 8..15 have fixed direction."""
    program = assemble_one(code)
    host.load_program(program, 0)
    config = SMConfig.for_program(program)
    config.set_set_pins(*control).set_out_pins(*data).set_in_pins(sense).set_jmp_pin(branch)
    config.set_in_shift(False, False, 32).set_out_shift(False, autopull, 32)
    host.sm_init(0, config)
    host.sm_set_pins(0, idle, drive)
    host.sm_set_pindirs(0, drive & 255, 255)
    for word in words:
        host.put(0, word)
    host.set_enabled(1)


def echo_us(host):
    """HC-SR04 TRIG 0, ECHO 1. Two clocks per iteration at 2 MHz."""
    _bus(host, """
.program sonar
    mov x, ~null
    set pins, 1 [23]
    set pins, 0
    wait 1 pin 0
measure:
    jmp pin count
    mov isr, ~x
    push
done:
    jmp done
count:
    jmp x-- measure
""", drive=1, sense=1, branch=1)
    return host.get_blocking(0)


def debug_id(host):
    """CC25xx already in debug mode, first ready indication low. DD 0, DC 1, 8 MHz."""
    start(host, """
.program debug_id
    pull
    set x, 7
cmd:
    set pins, 1
    out pins, 1 [3]
    set pins, 0
    jmp x-- cmd
    out pindirs, 1 [5]
    wait 0 pin 0
    set x, 15
read:
    set pins, 1 [4]
    in pins, 1
    set pins, 0 [2]
    jmp x-- read
    push
done:
    jmp done
""", width=2, control=1, outputs=3, words=[0x68000000])
    return host.get_blocking(0)


def fifo_load(host, values):
    """SN74ALS232B, D on 0..3, LDCK 4, /FULL 5, 8 MHz."""
    _bus(host, """
.program fifo_load
    pull
    wait 1 pin 0
    out pins, 4 [2]
    set pins, 1 [2]
    set pins, 0 [2]
""", drive=31, control=(4, 1), data=(0, 4), sense=5)
    for v in values:
        if not 0 <= v < 16:
            raise ValueError("four-bit FIFO")
        host.put_blocking(0, v << 28)


def convert(host, channel):
    """ADC0808 at 8 MHz with external converter clock. ABC, ALE, START, OE,
    EOC on 0..6. Data on the eight dedicated input pins.
    """
    if not 0 <= channel < 8:
        raise ValueError("expected channel 0..7")
    _bus(host, """
.program convert
    pull
    out pins, 3 [3]
    set pins, 1 [3]
    set pins, 0 [23]
    set pins, 2 [3]
    set pins, 0
    wait 0 gpio 6
    wait 1 gpio 6
    set pins, 4 [7]
    in pins, 8
    set pins, 0
    push
done:
    jmp done
""", drive=63, data=(0, 3), control=(3, 3), sense=8, words=[channel << 29])
    return host.get_blocking(0)


def printer(host, message):
    """IEEE 1284 compatibility at 4 MHz. /STROBE, BUSY, /FAULT, D on 8..15."""
    _bus(host, """
.program printer
    pull
ready:
    wait 0 pin 0
    wait 1 pin 1
    jmp pin ready
    out pins, 8 [3]
    set pins, 0 [3]
    set pins, 1 [3]
""", drive=0xff01, idle=1, data=(8, 8), sense=1, branch=1)
    for byte in bytes(message):
        host.put_blocking(0, byte << 24)


def ti_link(host, value):
    """TI-8x, 1 MHz. Pull down tip (0) or ring (1), wait for the other."""
    if not 0 <= value < 256:
        raise ValueError("expected one byte")
    start(host, """
.program ti_link
    pull
    set x, 7
bit:
    out y, 1
    jmp !y send_zero
    set pindirs, 2
    wait 0 pin 0
    set pindirs, 0
    wait 1 pin 0
    jmp advance
send_zero:
    set pindirs, 1
    wait 0 pin 1
    set pindirs, 0
    wait 1 pin 1
advance:
    jmp x-- bit
""", width=2, outputs=0, words=[int(f"{value:08b}"[::-1], 2) << 24])


def hdb3(host, value):
    """16 bits at 2048 kbit/s, 16.384 MHz. Positive and negative marks
    on 0 and 1. Start just after a negative violation.
    """
    if not 0 <= value < 65536:
        raise ValueError("expected 16 bits")
    symbols = []
    zeros = marks = 0
    polarity = 2
    for bit in f"{value:016b}":
        if bit == "1":
            polarity ^= 3
            marks += 1
            zeros = 0
            symbols.append(polarity)
        else:
            symbols.append(0)
            zeros += 1
            if zeros == 4:
                if marks % 2 == 0:
                    polarity ^= 3
                    symbols[-4] = polarity
                symbols[-1] = polarity
                zeros = marks = 0
    _bus(host, """
.program hdb3
    pull
    set x, 15
bit:
    out pins, 2 [3]
    set pins, 0 [2]
    jmp x-- bit
""", drive=3, data=(0, 2), control=(0, 2),
         words=[sum(s << (30-2*i) for i, s in enumerate(symbols))])


def codirectional(host, pair):
    """G.703 64 kbit/s at 2.048 MHz. Two octets, +/- on pads 0 and 1."""
    if len(pair) != 2:
        raise ValueError("expected two octets")
    words = []
    polarity = 2
    for byte in bytes(pair):
        word = 0
        for k in reversed(range(8)):
            if k:
                polarity ^= 3
            block = 0x50 if byte & (1 << k) else 0x44
            word = word << 8 | block * polarity
            if k in (4, 0):
                words.append(word)
                word = 0
    _bus(host, """
.program codirectional
    out pins, 2 [7]
""", drive=3, data=(0, 2), words=words, autopull=True)


def genesis(host, directions, abc_start):
    """Three-button pad at 1 MHz. UDLR on 0..3, B/A and C/Start on 4..5,
    select on 6. Arguments are pressed masks in UDLR and ABCS order, LSB first.
    """
    if not 0 <= directions < 16 or not 0 <= abc_start < 16:
        raise ValueError("expected two four-bit pressed masks")
    high = directions | (abc_start & 6) << 3
    low = (directions & 3) | 12 | (abc_start & 1) << 4 | (abc_start & 8) << 2
    _bus(host, """
.program genesis
    pull
    wait 1 pin 0
    out pins, 6
    wait 0 pin 0
    out pins, 6
""", drive=63, idle=63, sense=6, data=(0, 6),
         words=[((high << 6 | low) ^ 0xfff) << 20])


def cobra(host, controls):
    """GamePad Cobra, 1 MHz, toggle one of pads 0..1 for each bit."""
    if not 0 <= controls < (1 << 25) or controls & 1:
        raise ValueError("expected 25 bits with extension flag clear")
    frame = 0x41041040
    for group in range(5):
        frame |= ((controls >> (5*group)) & 31) << (7+6*group)
    levels = word = 0
    words = []
    for i in range(36):
        levels ^= 1 << (frame >> i & 1)
        word = word << 2 | levels
        if i % 12 == 11:
            words.append(word << 8)
            word = 0
    _bus(host, """
.program cobra
    pull
    set x, 11
bit:
    out pins, 2 [9]
    jmp x-- bit
""", drive=3, data=(0, 2), words=words)


def grip(host, controls):
    """Gravis GamePad Pro at 1 MHz, clock 0, data 1, LSB first."""
    if not 0 <= controls < (1 << 24) or controls & 0xfe4210:
        raise ValueError("reserved framing bits")
    frame = 0x7c0000 | controls
    _bus(host, """
.program grip
    pull
    set x, 23
bit:
    out pins, 1 [4]
    set pins, 0 [4]
    set pins, 1 [3]
    jmp x-- bit
""", drive=3, idle=1, data=(1, 1), words=[int(f"{frame:024b}"[::-1], 2) << 8])


def interact(host, axes, buttons):
    """HammerHead/FX, triggered on 4, clock on 3, three lanes on 0..2.
    At 1 MHz, send a single report with neutral hat and auxiliary buttons.
    """
    if not 0 <= buttons < 256:
        raise ValueError("expected eight button bits")
    rx, ry, x, y = bytes(axes)
    lanes = (0x0c000000 | buttons << 16 | x << 8 | rx,
             0x02000000 | y << 8 | ry, 0x62020000)
    words = []
    for shift in (24, 16, 8, 0):
        word = 0
        for bit in reversed(range(shift, shift+8)):
            word = word << 3 | sum((lane >> bit & 1) << i for i, lane in enumerate(lanes))
        words.append(word << 8)
    _bus(host, """
.program interact
    wait 1 pin 0
    set y, 3
group:
    pull
    set x, 7
bit:
    out pins, 3 [4]
    set pins, 1 [4]
    set pins, 0 [3]
    jmp x-- bit
    jmp y-- group
done:
    jmp done
""", drive=15, control=(3, 1), data=(0, 3), sense=4, words=words)
