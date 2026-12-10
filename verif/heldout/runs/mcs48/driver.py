"""Intel MCS-48 external program memory bus: the host's side of `mcs48.pio`.

The chip plays the processor (an 8035 or 8039, which have no program memory
of their own and fetch every instruction from outside): it puts the program
counter on BUS and port 2, strobes ALE, floats BUS, pulls /PSEN low and takes
the byte the memory answers with. The host says where to fetch from and gets
the bytes.

    cpu = Mcs48Cpu(host, 0, prog)           # machine 0
    code = cpu.fetch(0x000, 16)             # sixteen bytes from address 0

Wiring (fixed by the program's pin bases):

    pads 0..7    BUS DB0..DB7      bidirectional
    pads 8..11   P20..P23          A8..A11 during a fetch, port data otherwise
    pad 12       ALE
    pad 13       /PSEN
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "sw"))
if SW not in sys.path:
    sys.path.insert(0, SW)

from mimic.asm import assemble          # noqa: E402
from mimic.host import SMConfig         # noqa: E402
from mimic import regs as R             # noqa: E402

BUS, P2, ALE, PSEN = 0, 8, 12, 13       # first pad of each group
TICKS_PER_CYCLE = 28                    # one machine cycle of the program


def program(source=None, name="mcs48_cpu"):
    """The assembled program (or one from `source`, for the tests that break it)."""
    if source is None:
        source = open(os.path.join(HERE, "mcs48.pio")).read()
    return assemble(source)[name]


class Mcs48Cpu:
    """`div`: chip clocks per tick. 2 gives a machine cycle of 56 clocks
    (1.4 us at 40 MHz, the 8049's range); 4 gives 2.8 us (the 8048's and
    8035's: their shortest cycle is 2.5 us). `port2`: what the lower half
    of port 2 holds outside the fetches (after reset the ports are high)."""

    def __init__(self, host, sm, prog=None, div=2, port2=0xF):
        self.host, self.sm = host, sm
        self.port2 = port2 & 0xF
        prog = prog or program()
        # first of all: the /PSEN pad is driven inverted, so it goes high now
        # and "side bit 1" in the program means "/PSEN low"
        host.bus.write(R.PAD_OUT_INV, 1 << PSEN)
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(BUS, 12)              # mov pins / mov pindirs: BUS and P20..P23
        c.set_in_pins(BUS)
        c.set_sideset_pins(ALE)              # ALE, /PSEN
        c.set_out_shift(True, False, 32)     # address first, from the low end
        c.set_in_shift(False, False, 32)     # shift left: the byte ends at the low end
        c.set_mov_status(False, 1)           # STATUS: all ones while the TX FIFO is empty
        c.set_clkdiv(div)
        host.sm_init(sm, c)
        # the levels of a bus at rest, before the machine runs: ALE low,
        # /PSEN high, port 2 its data, BUS not driven
        host.sm_set_pins(sm, self.port2 << P2, 0x3F00)
        host.sm_set_pindirs(sm, 0, 0xFF)
        host.set_enabled(1 << sm)

    def start(self, addr, count=1):
        """Queue one run of `count` fetches (1..256) from `addr` on. The run
        must stay inside one half of the memory: the processor's counter
        goes from 7FF to 000 and leaves bit 11 alone (manual, 3.1.2)."""
        if not 1 <= count <= 256:
            raise ValueError("a run is 1 to 256 fetches")
        if not 0 <= addr < 0x1000:
            raise ValueError("the program counter has 12 bits")
        if (addr & 0x7FF) + count > 0x800:
            raise ValueError("a run may not pass address 7FF")
        self.host.put_blocking(self.sm, (~addr & 0xFFF) | ((count - 1) << 12) | (self.port2 << 28))

    def take(self, count):
        """The next `count` instruction bytes fetched."""
        return [self.host.get_blocking(self.sm) & 0xFF for _ in range(count)]

    def fetch(self, addr, count=1):
        """Fetch `count` bytes as the processor would running straight on
        from `addr`: consecutive addresses, wrapping from 7FF to 000 inside
        the same half. Returns the bytes."""
        out = []
        while count:
            n = min(count, 256, 0x800 - (addr & 0x7FF))
            self.start(addr, n)
            out += self.take(n)
            addr = (addr & 0x800) | ((addr + n) & 0x7FF)
            count -= n
        return out


class Mcs48Stream:
    """The other role, as far as it goes: the chip answers a processor's
    fetches with bytes the host queued beforehand, in order (`mcs48_mem` in
    mcs48.pio says why it cannot be a real memory). Wiring: BUS on pads
    0..7, A8..A11 on input pads 8..11, ALE on input pad 12, /PSEN on input
    pad 13. `wdt_log2`: 5 for an 8049's cycle, 6 for an 8048's."""

    def __init__(self, host, sm, prog=None, wdt_log2=5):
        self.host, self.sm = host, sm
        prog = prog or program(name="mcs48_mem")
        host.bus.write(R.PAD_IN_INV, 1 << PSEN)      # the program reads /PSEN as "fetch"
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(BUS, 8)
        c.set_in_pins(BUS)
        c.set_jmp_pin(ALE)
        c.set_out_shift(True, False, 32)
        c.set_in_shift(False, False, 32)
        c.set_host_width(16)                         # two bytes on SPI for a byte out or an address in
        c.set_watchdog(prog.public["quiet"], wdt_log2)
        c.set_clkdiv(1)
        host.sm_init(sm, c)
        host.sm_set_pindirs(sm, 0, 0xFF)
        host.set_enabled(1 << sm)

    def room(self):
        return not self.host.tx_full(self.sm)

    def queue(self, byte):
        """One more byte for the processor's next fetches."""
        self.host.put_blocking(self.sm, byte)

    def addresses(self):
        """The addresses of the fetches answered since the last call."""
        out = []
        while not self.host.rx_empty(self.sm):
            out.append(self.host.get(self.sm) & 0xFFF)
        return out
