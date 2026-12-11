"""The chip's host port driven from a Raspberry Pi Pico's own PIO.

The Pico's hardware SPI can move one bit to a clock. The chip can take the
data of its FIFOs four bits to a clock (SYSCFG.HOSTNIB_W and HOSTNIB_R,
docs/registers.md, "SPI framing"), on pins an SPI controller does not have.
A PIO machine of the Pico has them: this module is one PIO program that
does every transaction of the host port, on one line or on four.

    >>> import pio_port
    >>> host = pio_port.connect()         # in place of pico_fpga.connect()
    >>> host.bus.write(pio_port.R.SYSCFG, pio_port.FOUR_LINES)
    >>> host.put(0, 0x12345678)           # this word travels four bits to a clock

To try the wires, before anything else:

    >>> pio_port.check(host)              # words through a FIFO and back, on one line and on four

Wiring for the DE10-Standard build (flow/fpga/de10_standard), all 3.3 V.
The first five wires are the ones pico_fpga.py uses; the six below them are
new and only needed for four lines. With them left out everything on one
line still works.

    Pico              FPGA header          the chip's pin
    GP17 (pin 22)     GPIO[0],  pin 1      chip select
    GP18 (pin 24)     GPIO[1],  pin 2      SCK
    GP19 (pin 25)     GPIO[2],  pin 3      MOSI; bit 0 of a half byte written
    GP16 (pin 21)     GPIO[3],  pin 4      MISO; bit 3 of a half byte read
    GND               a GND pin
    GP20 (pin 26)     GPIO[20], pin 23     pin 11 in: bit 1 written
    GP21 (pin 27)     GPIO[21], pin 24     pin 12 in: bit 2 written
    GP22 (pin 29)     GPIO[22], pin 25     pin 13 in: bit 3 written
    GP13 (pin 17)     GPIO[26], pin 31     pin 8 out:  bit 0 read
    GP14 (pin 19)     GPIO[27], pin 32     pin 9 out:  bit 1 read
    GP15 (pin 20)     GPIO[4],  pin 5      pin 10 out: bit 2 read

SW9 on the board must be down, or the chip's pins 11 to 13 come from the
switches and not from the header.

The program was run against the chip's Verilog before it was run on a Pico:
the Pico's PIO and this chip speak the same instructions, so the chip's
reference model plays the Pico's machine, pin to pin with the Verilog
(`driven_by_a_pico_s_pio` in test/test.py). What that cannot show is the
MicroPython side of `connect()`, the wires and the edges. `connect()` checks
one thing itself: that MicroPython assembled the program below into the
same instruction words as were simulated.

How one transaction goes. The host puts 32-bit words into the machine's TX
FIFO: first the number of SCK cycles the data takes, less one; then one
string of bits, top bit first: the command byte, four bits that say what
the data does, the data if it is written, and at least one bit of padding up
to a whole word. (Four bits, though two would hold the four values: a PIO
machine does not carry one `out` over from one word to the next. An `out
pins, 4` with two bits left in the word sends those two and two zeros. With
twelve bits before the data, every four-bit piece lies inside one word.) The machine clocks the command byte out on MOSI, then the
data out or in, and at every rising edge it clocks out it also takes the
four input lines. What it takes goes to the host a byte at a time (two
samples of four lines each). After the last clock it sends one byte of
zeros, so the host knows when to let go of chip select.
"""
from mimic import regs as R
from mimic.host import Host, SMConfig
from mimic.program import Program
from mimic.spi import SpiBus

FOUR_LINES = 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB

# What the data does (the four bits after the command byte).
READ, WRITE_4, WRITE_1, NO_DATA = 0, 1, 2, 3

# The program, as pioasm takes it. Every instruction sets SCK (side-set).
# SCK's period is eight of the machine's clocks: `[3]` makes four of one.
SOURCE = """
.program host_port
.side_set 1
.wrap_target
    out y, 32          side 0       ; SCK cycles of data, less one
    set x, 7           side 0
cmd:
    out pins, 1        side 0 [3]   ; the command byte on MOSI, top bit first
    in pins, 4         side 1       ; the four input lines at the rising edge
    jmp x-- cmd        side 1 [2]
    out x, 4           side 0       ; 0 read, 1 write on four lines, 2 write on one, 3 no data
    jmp !x rd          side 0
    jmp x-- not_read   side 0
not_read:
    jmp !x wr4         side 0
    jmp x-- not_four   side 0
not_four:
    jmp !x wr1         side 0
    jmp done           side 0
wr1:
    out pins, 1        side 0 [3]
    jmp y-- wr1        side 1 [3]
    jmp done           side 0
wr4:
    out pins, 4        side 0 [3]
    jmp y-- wr4        side 1 [3]
    jmp done           side 0
rd:
    nop                side 0 [3]
    in pins, 4         side 1
    jmp y-- rd         side 1 [2]
done:
    out null, 32       side 0       ; drop the padding
    in null, 8         side 0       ; one byte of zeros: the transaction is over
.wrap
"""

# The same program as instruction words (sw/tests/test_pio_port.py holds this
# list to SOURCE with this project's assembler and with pioasm).
WORDS = (24640, 57383, 25345, 20484, 4674, 24612, 50, 72, 47, 74, 44, 21, 25345, 5004, 21, 25348, 5007, 21,
         41794, 20484, 4754, 24672, 16488)

SM_CLOCKS_PER_SCK = 8


def frame(tx, four):
    """The words for the machine's TX FIFO, and what the data does, for the
    transaction whose bytes on the wire are `tx` (command byte first).
    `four`: the data travels on four lines."""
    data = len(tx) - 1
    if data == 0:
        mode, cycles = NO_DATA, 1
    elif tx[0] & 0x80:
        mode, cycles = (WRITE_4, 2 * data) if four else (WRITE_1, 8 * data)
    else:
        mode, cycles = READ, (2 if four else 8) * data
    bits, n = tx[0] << 4 | mode, 12
    if mode in (WRITE_4, WRITE_1):
        for byte in tx[1:]:
            bits, n = bits << 8 | byte, n + 8
    pad = 32 - n % 32                   # 1 to 32: never none, or the machine would wait for a word
    bits, n = bits << pad, n + pad
    words = [cycles - 1]
    for shift in range(n - 32, -1, -32):
        words.append(bits >> shift & 0xFFFFFFFF)
    return words, mode


def line3(sample_bytes):
    """One byte from four that the machine sent while eight bits passed on
    one line: bit 3 of each of the eight samples is MISO."""
    value = 0
    for b in sample_bytes:
        value = value << 2 | (b >> 6 & 2) | (b >> 3 & 1)
    return value


class PioPort:
    """The exchange functions `mimic.spi.SpiBus` wants, on a PIO machine.

    `put(word)` puts a word into the machine's TX FIFO and `get()` takes a
    byte from its RX FIFO, both waiting as long as they must (on the Pico:
    `StateMachine.put` and `StateMachine.get`). `select(level)` sets the
    chip select line.
    """

    def __init__(self, put, get, select):
        self.put, self.get, self.select = put, get, select

    def _run(self, tx, four):
        words, mode = frame(tx, four)
        self.select(0)
        for word in words:
            self.put(word)
        rx = bytearray(len(tx))
        rx[0] = line3([self.get() for _ in range(4)])           # the status byte
        if mode == READ:
            for i in range(1, len(tx)):
                rx[i] = self.get() if four else line3([self.get() for _ in range(4)])
        self.get()                                              # the byte of zeros: all clocks are out
        self.select(1)
        return rx

    def xfer(self, tx):
        return self._run(tx, False)

    def xfer_nibble(self, tx):
        return self._run(tx, True)


def connect(spi_hz=1000000, clk_hz=24000000, machine=0):
    """A `Host` for the chip on the wiring above. `spi_hz` is SCK's rate and
    must be no more than an eighth of the chip's clock, `clk_hz`."""
    if spi_hz * 8 > clk_hz:
        raise ValueError("SCK must be no faster than clk / 8")
    import rp2
    from machine import Pin

    @rp2.asm_pio(sideset_init=rp2.PIO.OUT_LOW, out_init=(rp2.PIO.OUT_LOW,) * 4,
                 out_shiftdir=rp2.PIO.SHIFT_LEFT, in_shiftdir=rp2.PIO.SHIFT_LEFT,
                 autopull=True, pull_thresh=32, autopush=True, push_thresh=8)
    def host_port():                    # SOURCE again, in MicroPython's own words
        wrap_target()                                   # noqa: F821
        out(y, 32)              .side(0)                # noqa: F821
        set(x, 7)               .side(0)                # noqa: F821
        label("cmd")                                    # noqa: F821
        out(pins, 1)            .side(0)[3]             # noqa: F821
        in_(pins, 4)            .side(1)                # noqa: F821
        jmp(x_dec, "cmd")       .side(1)[2]             # noqa: F821
        out(x, 4)               .side(0)                # noqa: F821
        jmp(not_x, "rd")        .side(0)                # noqa: F821
        jmp(x_dec, "not_read")  .side(0)                # noqa: F821
        label("not_read")                               # noqa: F821
        jmp(not_x, "wr4")       .side(0)                # noqa: F821
        jmp(x_dec, "not_four")  .side(0)                # noqa: F821
        label("not_four")                               # noqa: F821
        jmp(not_x, "wr1")       .side(0)                # noqa: F821
        jmp("done")             .side(0)                # noqa: F821
        label("wr1")                                    # noqa: F821
        out(pins, 1)            .side(0)[3]             # noqa: F821
        jmp(y_dec, "wr1")       .side(1)[3]             # noqa: F821
        jmp("done")             .side(0)                # noqa: F821
        label("wr4")                                    # noqa: F821
        out(pins, 4)            .side(0)[3]             # noqa: F821
        jmp(y_dec, "wr4")       .side(1)[3]             # noqa: F821
        jmp("done")             .side(0)                # noqa: F821
        label("rd")                                     # noqa: F821
        nop()                   .side(0)[3]             # noqa: F821
        in_(pins, 4)            .side(1)                # noqa: F821
        jmp(y_dec, "rd")        .side(1)[2]             # noqa: F821
        label("done")                                   # noqa: F821
        out(null, 32)           .side(0)                # noqa: F821
        in_(null, 8)            .side(0)                # noqa: F821
        wrap()                                          # noqa: F821

    if tuple(host_port[0]) != WORDS:
        raise RuntimeError("MicroPython assembled the port's program differently from the one that was simulated")
    select = Pin(17, Pin.OUT, value=1)
    for n in (13, 14, 15, 16):
        Pin(n, Pin.IN, Pin.PULL_DOWN)   # a line that is not wired reads 0
    sm = rp2.StateMachine(machine, host_port, freq=SM_CLOCKS_PER_SCK * spi_hz,
                          sideset_base=Pin(18), out_base=Pin(19), in_base=Pin(13))
    sm.active(1)
    port = PioPort(sm.put, sm.get, select.value)
    return Host(SpiBus(port.xfer, xfer_nibble=port.xfer_nibble))


# pull block / mov isr, osr / push block / jmp 0: what goes into the TX FIFO comes out of the RX FIFO
ECHO = Program("echo", [0x80A0, 0xA0C7, 0x8020, 0x0000], wrap_target=0, wrap=3)


def count(host, lines, rounds=50, seed=1, machine=1):
    """Words through the chip's machine `machine` and back, four in a
    transaction, `rounds` times: written to its TX FIFO, moved by the
    machine to its RX FIFO, read from there. `lines` is 1 or 4. Returns how
    many came back wrong and how many were sent, and the first one that was
    wrong (sent, came back) or None."""
    bus = host.bus
    before = bus.read(R.SYSCFG)
    host.set_enabled(1 << machine, False)
    host.load_program(ECHO, machine)
    host.sm_init(machine, SMConfig())
    bus.write(R.SYSCFG, before & ~FOUR_LINES | (FOUR_LINES if lines == 4 else 0))
    host.set_enabled(1 << machine)
    wrong, first, x = 0, None, seed
    for _ in range(rounds):
        words = []
        for _ in range(4):
            x = (x * 1103515245 + 12345) & 0xFFFFFFFF
            words.append((x >> 8 ^ x << 13) & 0xFFFFFFFF)
        bus.write_stream(R.sm_reg(machine, R.SM_TXF), words)
        bus.idle(40)                    # the machine moves a word in three clocks
        back = bus.read_stream(R.sm_reg(machine, R.SM_RXF), 4)
        for sent, got in zip(words, back):
            if sent != got:
                wrong += 1
                if first is None:
                    first = (sent, got)
    host.set_enabled(1 << machine, False)
    bus.write(R.SYSCFG, before)
    return wrong, 4 * rounds, first


def check(host, rounds=50, say=print):
    """The wires, counted: the same words on one line and on four. If one
    line is right and four are not, look at the six wires that only the
    four lines use. True if every word came back as it was sent."""
    good = True
    for lines in (1, 4):
        wrong, sent, first = count(host, lines, rounds)
        say("%d line%s: %d of %d words wrong%s" % (
            lines, "" if lines == 1 else "s", wrong, sent,
            "" if first is None else "; the first: sent %08x, came back %08x" % first))
        good = good and wrong == 0
    return good
