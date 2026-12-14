"""MICROWIRE controller and a store-backed peripheral for AN-452.

Four consecutive bidirectional pads are DI, SK, CS and DO, named from
the peripheral's point of view. Start with the bus idle and CS low.
"""
from mimic import isa
from mimic.host import SMConfig


def _config(prog, base):
    if not 0 <= base <= 4:
        raise ValueError("need four consecutive pads in 0..7")
    c = SMConfig.for_program(prog)
    return c.set_in_shift(False, False, 32).set_out_shift(False, False, 32)


class Microwire:
    """At 40 MHz the default divider gives SK = 250 kHz."""

    def __init__(self, host, sm, prog, base=0, divider=20):
        self.host, self.sm, self.divider = host, sm, divider
        c = _config(prog, base)
        c.set_out_pins(base, 1).set_set_pins(base, 1).set_in_pins(base + 3)
        c.set_sideset_pins(base + 1).set_mov_status(False, 1)
        c.set_clkdiv(divider)
        host.load_program(prog, sm)
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, 7 << base)
        host.sm_set_pindirs(sm, 7 << base, 7 << base)
        host.set_enabled(1 << sm)

    def transfer(self, value, bits, quiet=1):
        """Clock exactly bits (1..64), MSB first, and return all DO samples.
        Keep CS low for at least quiet bit periods before returning.
        """
        if not 1 <= bits <= 64 or not 0 <= value < 1 << bits:
            raise ValueError("expected a value fitting 1..64 bits")
        if not 1 <= quiet <= 1 << 32:
            raise ValueError("invalid CS-low delay")
        last = bits - 32 if bits > 32 else bits
        header = ((last - 1) << 27) | ((bits > 32) << 26)
        self.host.put_blocking(self.sm, header)
        if bits > 32:
            self.host.put_blocking(self.sm, value >> last)
        self.host.put_blocking(self.sm, (value << (32 - last)) & 0xffffffff)
        self.host.put_blocking(self.sm, quiet - 1)
        # A direct model bus can otherwise poll every single clock and
        # starve a target sharing the store. Real SPI already has gaps.
        # Completion always comes from the final push, even if idle is
        # a no-op (hardware) or the estimate is short.
        self.host.bus.idle(int(8 * self.divider * (bits + quiet)))
        upper = self.host.get_blocking(self.sm) if bits > 32 else 0
        return (upper << last) | self.host.get_blocking(self.sm)


class NM93C06A:
    """AN-452 pp. 6-8. Use a 40 MHz chip clock and SK at 250 kHz."""

    def __init__(self, bus):
        if bus.divider != 20:
            raise ValueError("use divider 20 for 250 kHz SK and a 10 ms programming delay")
        self.bus = bus

    @staticmethod
    def _address(addr):
        if not 0 <= addr < 16:
            raise ValueError("expected register 0..15")
        return addr

    def enable(self, on=True):
        self.bus.transfer(0x130 if on else 0x100, 9)

    def read(self, addr):
        reply = self.bus.transfer((0x180 | self._address(addr)) << 17, 26)
        if reply & 0x10000:
            raise OSError("missing dummy zero")
        return reply & 0xffff

    def _program(self, command, value):
        if not 0 <= value <= 0xffff:
            raise ValueError("expected a 16-bit word")
        self.bus.transfer((command << 16) | value, 25, quiet=2500)

    def write(self, addr, value):
        self._program(0x140 | self._address(addr), value)

    def write_all(self, value):
        self._program(0x110, value)

    def erase_all(self):
        self.bus.transfer(0x120, 9, quiet=2500)

    def erase(self, addr):
        self.bus.transfer(0x1c0 | self._address(addr), 9, quiet=2500)


def target(host, sm, prog, words, base=0):
    """Serve 16 volatile words, READ, WRITE, EWEN and EWDS. Requires
    complete frames. Unsupported commands wait for deselection.
    """
    if len(words) != 16 or any(not 0 <= v <= 0xffff for v in words):
        raise ValueError("expected 16 words of 16 bits")
    c = _config(prog, base)
    c.set_in_pins(base).set_sideset_pins(base + 3)
    c.set_out_pins(base + 3, 1).set_set_pins(base + 3, 1)
    host.load_program(prog, sm)
    host.sm_init(sm, c)
    host.sm_set_pindirs(sm, 0, 1 << (base + 3))
    host.sm_exec(sm, isa.encode_set(isa.SET_Y, 0))  # writes initially disabled

    # Start + opcode + six bits index words 0x100..0x1ff. For READ and
    # WRITE only A3..A0 count. OUT PC takes the top five returned bits.
    pc = prog.public
    table = [pc["deselect"] << 11] * 256
    for addr in range(64):
        table[0x80 | addr] = (pc["reading"] << 11) | (addr & 15)
        table[0x40 | addr] = (pc["writing"] << 11) | 0x400 | (addr & 15)
        if addr >> 4 in (0, 3):
            table[addr] = (pc["control"] << 11) | (int(addr >= 48) << 10)
    host.store_write(0, words)
    host.store_write(0x100, table)
    host.look_up(sm, writes=True)
    host.set_enabled(1 << sm)
