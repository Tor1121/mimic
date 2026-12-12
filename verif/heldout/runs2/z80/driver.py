"""The bus of a Z80 CPU, from the side of the processor: the host's part of
`z80.pio`.

The chip plays the processor's bus pins. The host says which machine cycles
to run (an op code fetch, a memory read or write, an input or an output),
with the address and, for a write, the data; the chip runs each with the
timing of the manual's figures and hands back what it read.

    bus = Z80Bus(host, div=5)                  # 4 MHz at a 40 MHz chip clock
    op, = bus.run([("fetch", 0x0)])            # one M1 cycle
    bus.run([("mem_wr", 0x5, 0xA5), ("io_rd", 0x3)])

Wiring (fixed by the pin bases below):

    pads 0..7     D0..D7        bidirectional
    pads 8..10    A0..A2        the three address lines there is a pad for
    pad 11        /M1
    pad 12        /MREQ
    pad 13        /IORQ
    pad 14        /RD
    pad 15        /WR

A13..A3, /RFSH, /HALT and /BUSACK have no pad: the chip has sixteen pads
that can drive, and the eight data lines and five strobes leave three.
/WAIT, /INT, /NMI, /BUSREQ and /RESET are not read.

Three machines: `cpu` (0) makes the address and the strobes and drives the
data bus in a write; `sample` (1) takes the data bus at the edge that ends a
read; `release` (2) lets the data bus go at the end of a write cycle.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "sw"))
if SW not in sys.path:
    sys.path.insert(0, SW)

from mimic.asm import assemble          # noqa: E402
from mimic.host import SMConfig         # noqa: E402
from mimic import regs as R, isa        # noqa: E402

DATA, ADDR, M1, MREQ, IORQ, RD, WR = 0, 8, 11, 12, 13, 14, 15     # pads
ADDR_LINES = 3
CPU, SAMPLE, RELEASE = 0, 1, 2                                     # machines
READS = ("fetch", "mem_rd", "io_rd")
T_STATES = {"fetch": 4, "mem_rd": 3, "mem_wr": 3, "io_rd": 4, "io_wr": 4}
BURST = 8                               # cycles queued at once: the depth of the joined FIFOs


def programs(source=None):
    """The three assembled programs (or those of `source`, for the tests that break one)."""
    if source is None:
        source = open(os.path.join(HERE, "z80.pio")).read()
    return assemble(source)


class Z80Bus:
    """`div`: chip clocks per tick; a tick is half a T state, so the CPU
    clock this stands for is the chip's clock / (2 * div): 20 MHz for 1,
    10 MHz for 2, 4 MHz for 5 at 40 MHz."""

    def __init__(self, host, progs=None, div=2):
        self.host, self.div = host, div
        progs = progs or programs()
        cpu, smp, rel = progs["z80_cpu"], progs["z80_sample"], progs["z80_release"]
        if div == 1:
            # `in pins` shows a pad as it was two clocks before (the input
            # synchroniser). At two or more clocks a tick that is inside the
            # last half T state before the edge; at one clock a tick it is a
            # whole T state before, so the sampler takes one tick more, and
            # what it gets is the bus in the last clock before the edge.
            smp.instructions[0] |= 1 << 8       # `wait 1 irq 0 [1]`
        self.entry = dict(cpu.public)
        self.r = 0                      # the refresh register: counts op code fetches, seven bits
        self.group = BURST              # cycles queued together
        # the strobes are low-active: with the pads inverted, a 1 in the
        # program is "active", and the pads go high, to rest, with this write
        host.bus.write(R.PAD_OUT_INV, 1 << M1 | 1 << MREQ | 1 << IORQ | 1 << RD | 1 << WR)
        host.load_program(cpu, CPU)
        c = SMConfig.for_program(cpu)
        c.set_out_pins(DATA, 12)                # out pins: D0..D7, A0..A2, M1; pindirs: the data bus
        c.set_sideset_pins(MREQ)                # MREQ, IORQ, RD, WR
        c.set_out_shift(True, False, 32)
        c.set_fifo_join("tx")
        c.set_clkdiv(div)
        host.sm_init(CPU, c, initial_pc=self.entry["idle"])
        # X is the word the machine takes when the queue is empty: "go to idle"
        host.sm_exec(CPU, isa.encode_set(isa.SET_X, self.entry["idle"]))
        host.load_program(smp, SAMPLE)
        c = SMConfig.for_program(smp)
        c.set_in_pins(DATA)
        c.set_in_shift(False, True, 8)          # one byte a read, pushed as it is taken
        c.set_fifo_join("rx")
        c.set_clkdiv(div)
        host.sm_init(SAMPLE, c)
        host.load_program(rel, RELEASE)
        c = SMConfig.for_program(rel)
        c.set_out_pins(DATA, 8)
        c.set_clkdiv(div)
        host.sm_init(RELEASE, c)
        host.sm_set_pindirs(CPU, 0, 0xFF)       # the data bus is not driven at rest
        host.enable_in_sync(1 << CPU | 1 << SAMPLE | 1 << RELEASE)   # the three tick together from here on

    def word(self, cycle):
        """One machine cycle as the word the program takes: where to go in
        the program, then what `out pins` puts on D0..D7, A0..A2 and M1
        (data bits mean something only in a write), and for a fetch the
        same again for the refresh half of the cycle."""
        kind, addr = cycle[0], cycle[1]
        if not 0 <= addr < 1 << ADDR_LINES:
            raise ValueError("there are pads for A0..A%d only" % (ADDR_LINES - 1))
        data = cycle[2] if kind in ("mem_wr", "io_wr") else 0
        w = self.entry[kind] | (data | addr << 8 | (kind == "fetch") << 11) << 5
        if kind == "fetch":
            w |= (self.r & (1 << ADDR_LINES) - 1) << 8 << 17      # the refresh address, M1 off
            self.r = (self.r + 1) & 0x7F
        return w

    def idle(self):
        """The queue is empty and the last cycle is over."""
        return (self.host.tx_empty(CPU)
                and self.host.bus.read(R.sm_reg(CPU, R.SM_ADDR)) == self.entry["idle"])

    def run(self, cycles, timeout=100_000):
        """Run machine cycles: ("fetch", addr), ("mem_rd", addr),
        ("mem_wr", addr, data), ("io_rd", port), ("io_wr", port, data).
        Returns the bytes the reads took, in order. Up to eight cycles at a
        time are queued while the machine is held and then run one after
        the other with no clock between them, as the cycles of a
        processor's instructions follow each other; between two such
        groups the bus is at rest (no strobe active) while the host
        works."""
        got = []
        for k in range(0, len(cycles), self.group):
            group = cycles[k:k + self.group]
            for _ in range(timeout):
                if self.idle():
                    break
            else:
                raise TimeoutError("the bus never came to rest")
            self.host.set_enabled(1 << CPU, False)      # the dividers run on: the ticks stay in step
            for c in group:
                self.host.put(CPU, self.word(c))
            self.host.set_enabled(1 << CPU, True)
            for c in group:
                if c[0] in READS:
                    got.append(self.host.get_blocking(SAMPLE, timeout) & 0xFF)
        return got


class Z80Rom:
    """The other role: the chip answers a Z80's reads of the memory with
    the bytes the host put in the store (`z80_rom` in z80.pio). Wiring:
    D0..D7 on pads 0..7, A0..A4 on input pads 8..12, /MREQ on input pad
    13, /RD on input pad 14."""
    A, N_A, SEL, NRD, NWR = 8, 5, 13, 14, 15

    def __init__(self, host, content, progs=None, sm=0):
        self.host, self.sm = host, sm
        prog = (progs or programs())["z80_rom"]
        host.bus.write(R.PAD_IN_INV, 1 << self.SEL | 1 << self.NRD | 1 << self.NWR)
        self.write(content)
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(self.A)
        c.set_out_pins(DATA, 8)
        c.set_jmp_pin(self.SEL)
        c.set_in_shift(False, False, 32)
        c.set_out_shift(True, False, 32)
        c.set_clkdiv(1)
        host.sm_init(sm, c)
        host.sm_set_pindirs(sm, 0, 0xFF)
        # the store answers this machine's pushes: look up, by the byte
        host.bus.write(R.STREAM_RX, 1 << 31 | 1 << 30 | sm << 28 | 1 << 27)
        host.set_enabled(1 << sm)

    def write(self, content, at=0):
        """Bytes into the store from byte address `at` (even), two to a word."""
        content = list(content) + [0] * (len(content) & 1)
        self.host.store_write(at // 2, [content[k] | content[k + 1] << 8 for k in range(0, len(content), 2)])
