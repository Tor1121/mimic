"""LPC host (Intel Low Pin Count interface specification, rev. 1.1): what the
chip's own host does for `lpc.pio`.

One machine. Six pads: LAD[3:0] on four bidirectional pads in a row, LCLK
and LFRAME# on two more pads in a row (LCLK first). The chip is the LPC
*host* (the side that starts cycles); the peripheral (a Super I/O, a TPM,
...) is elsewhere on the wires. LAD needs the pull-ups the specification
asks for (section 10.4).

    lpc = LpcHost(sim.host, 0, prog, lad=0, clk=4)
    lpc.io_write(0x2E, 0x55)
    value = lpc.io_read(0x2F)
    lpc.mem_write(0xFFF80000, 0x12)
    value = lpc.mem_read(0xFFF80000)

Settings: divider 1 (LCLK is half the chip's clock, 20 MHz from 40 MHz; the
program's sampling is laid out for that divider and for the input
synchronisers switched on, which is the reset state). OSR shifts left with
autopull at 32, ISR shifts left without autopush, STATUS = "TX FIFO empty".

A request is two FIFO words, a stream of 64 bits used from the top:

    8 bits   nibbles the host side of the bus drives after START, less one
    8 bits   SYNC clocks to wait beyond the first before giving up
    4 bits   CYCTYPE + DIR
    16/32    ADDR, most significant nibble first
    (8       DATA of a write, low nibble first)

The answer is one word: {SYNC, DATA low nibble, DATA high nibble} in bits
11..0, or 0xFFFFFFFF if no peripheral answered and the cycle was aborted.
"""
import os
import sys

_SW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "sw")
if _SW not in sys.path:
    sys.path.insert(0, _SW)

from mimic.host import SMConfig          # noqa: E402

# CYCTYPE + DIR: bits 3:2 type, bit 1 direction, bit 0 reserved (0)
IO_READ, IO_WRITE, MEM_READ, MEM_WRITE = 0b0000, 0b0010, 0b0100, 0b0110

# SYNC
SYNC_READY, SYNC_SHORT_WAIT, SYNC_LONG_WAIT, SYNC_ERROR = 0b0000, 0b0101, 0b0110, 0b1010

NO_ANSWER = 0xFFFFFFFF


class LpcError(Exception):
    pass


class LpcHost:
    def __init__(self, host, sm, prog, lad=0, clk=4, sync_wait=8):
        """lad: the pad of LAD[0], LAD[1..3] follow (pads 0..7 only: they
        must be bidirectional). clk: the pad of LCLK, LFRAME# is the next.
        sync_wait: SYNC clocks beyond the first that a cycle waits for a
        peripheral that says "wait" (or says nothing) before it is aborted;
        up to 255."""
        assert 0 <= lad <= 4, "LAD[3:0] must be on bidirectional pads"
        self.host, self.sm, self.sync_wait = host, sm, sync_wait
        self.timeout = 1_000_000                  # bus accesses to wait for an answer before TimeoutError
        self.lad, self.clk, self.frame = lad, clk, clk + 1
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(lad, 4).set_set_pins(lad, 4).set_in_pins(lad).set_jmp_pin(lad + 2)
        c.set_sideset_pins(clk)
        c.set_out_shift(False, True, 32)          # most significant bits first, refilled by itself
        c.set_in_shift(False, False, 32)
        c.set_mov_status(False, 1)                # STATUS: all-ones while the TX FIFO is empty
        c.set_clkdiv_int_frac(1)
        host.sm_init(sm, c, initial_pc=prog.wrap_target)
        ctl = (1 << self.clk) | (1 << self.frame)
        host.sm_set_pins(sm, ctl, ctl | (15 << lad))      # LCLK and LFRAME# high, LAD latch 0000
        host.sm_set_pindirs(sm, ctl, ctl | (15 << lad))   # LAD not driven: the pull-ups hold it
        host.set_enabled(1 << sm)

    # ---- one cycle -------------------------------------------------------------
    def request(self, nibbles):
        """Queue a target cycle: `nibbles` is what the host side drives
        after START (CYCTYPE+DIR, ADDR, and DATA for a write)."""
        assert 1 <= len(nibbles) <= 11
        stream = ((len(nibbles) - 1) << 56) | (self.sync_wait << 48)
        for i, n in enumerate(nibbles):
            stream |= (n & 15) << (44 - 4 * i)
        self.host.put_blocking(self.sm, stream >> 32)
        self.host.put_blocking(self.sm, stream & 0xFFFFFFFF)

    def answer(self):
        """(SYNC, data byte) of the oldest cycle not yet collected.
        LpcError if nobody answered (the cycle was aborted on the bus)."""
        w = self.host.get_blocking(self.sm, self.timeout)
        if w == NO_ANSWER:
            raise LpcError("no peripheral answered; cycle aborted")
        return (w >> 8) & 15, ((w >> 4) & 15) | ((w & 15) << 4)

    @staticmethod
    def _addr(addr, n):
        return [(addr >> (4 * k)) & 15 for k in reversed(range(n))]     # most significant nibble first

    @staticmethod
    def _data(byte):
        return [byte & 15, byte >> 4]                                  # low nibble first

    def _done(self, what):
        sync, data = self.answer()
        if sync != SYNC_READY:
            raise LpcError("%s: SYNC %s" % (what, format(sync, "04b")))
        return data

    # ---- the four target cycles --------------------------------------------------
    def io_write(self, addr, byte):
        self.request([IO_WRITE] + self._addr(addr, 4) + self._data(byte))
        self._done("I/O write")

    def io_read(self, addr):
        self.request([IO_READ] + self._addr(addr, 4))
        return self._done("I/O read")

    def mem_write(self, addr, byte):
        self.request([MEM_WRITE] + self._addr(addr, 8) + self._data(byte))
        self._done("memory write")

    def mem_read(self, addr):
        self.request([MEM_READ] + self._addr(addr, 8))
        return self._done("memory read")


class LpcTarget:
    """The other role, `lpc_target` in lpc.pio: the chip as an LPC
    peripheral that answers every I/O cycle. One machine. LAD[3:0] on four
    bidirectional pads from `lad`; LCLK on pad lad + 4 and LFRAME# on
    lad + 5, both inputs. Only for a host whose LCLK period is eight chip
    clocks or more (see the program's comment)."""

    def __init__(self, host, sm, prog, lad=0):
        assert lad == 0 or lad == 1 or lad == 2, "LAD, LCLK and LFRAME# take six pads in a row"
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(lad).set_out_pins(lad, 4).set_set_pins(lad, 4).set_jmp_pin(lad + 1)
        c.set_in_shift(False, False, 32)          # first nibble ends up highest
        c.set_out_shift(True, False, 8)           # low nibble first; a byte per pull
        c.set_clkdiv_int_frac(1)
        host.sm_init(sm, c, initial_pc=prog.wrap_target)
        host.sm_set_pins(sm, 0, 15 << lad)        # the SYNC that is driven first: 0000
        host.sm_set_pindirs(sm, 0, 15 << lad)
        host.set_enabled(1 << sm)

    def queue(self, byte):
        """The byte the next I/O read is answered with."""
        self.host.put(self.sm, byte & 0xFF)

    def cycles(self):
        """What hosts have done so far: ("io_read", addr, None) or
        ("io_write", addr, byte), oldest first."""
        out = []
        while not self.host.rx_empty(self.sm):
            w = self.host.get(self.sm)
            if (w >> 24) & 2:                     # a write: CYCTYPE, 4 x ADDR, 2 x DATA
                out.append(("io_write", (w >> 8) & 0xFFFF, ((w >> 4) & 15) | ((w & 15) << 4)))
            else:
                out.append(("io_read", w & 0xFFFF, None))
        return out
