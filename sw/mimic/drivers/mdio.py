"""MDIO Clause 22 and 45 controller for sw/examples/mdio.pio.

    bus = Mdio(host, sm, progs["mdio"], mdc, mdio, clk_hz)
    bus.write(1, 0, 0x1200)
    status = bus.read(1, 1)
"""
from .. import isa, regs as R
from ..host import SMConfig


def _sink_program(prog):
    # Keep the side-set and delays. Shift 1 for a low and 0 for release.
    changes = {
        isa.encode_set(isa.SET_PINS, 1): isa.encode_set(isa.SET_PINDIRS, 0),
        isa.encode_set(isa.SET_PINDIRS, 1): isa.encode_set(isa.SET_PINDIRS, 0),
        isa.encode_set(isa.SET_PINS, 0): isa.encode_set(isa.SET_PINDIRS, 1),
        isa.encode_out(isa.OUT_PINS, 1, 3): isa.encode_out(isa.OUT_PINDIRS, 1, 3),
    }
    words = prog.instructions
    if any(words.count(op) != 1 for op in changes):
        raise ValueError("open drain needs the stock mdio program")
    return [changes.get(op, op) for op in words]


class Mdio:
    """MDC runs at 1 MHz. MDIO needs a bidirectional pad and a pull-up."""

    def __init__(self, host, sm, prog, mdc, mdio, clk_hz, open_drain=False):
        if not 0 <= mdio < 8 or not 0 <= mdc < 16 or mdc == mdio:
            raise ValueError("use distinct pads, MDIO on 0..7")
        if open_drain and (host.bus.read(R.PAD_OE_INV) | host.bus.read(R.PAD_OUT_INV)) & (1 << mdio):
            raise ValueError("open drain needs uninverted MDIO")
        self.host, self.sm = host, sm
        self.open_drain = open_drain
        c = SMConfig.for_program(prog)
        c.set_sideset_pins(mdc).set_set_pins(mdio, 1).set_out_pins(mdio, 1).set_in_pins(mdio)
        c.set_out_shift(False, False, 32).set_in_shift(False, False, 32)
        c.set_clkdiv(clk_hz / 8_000_000)
        host.load_program(_sink_program(prog) if open_drain else prog, sm)
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, (1 << mdc) | (1 << mdio))
        host.sm_set_pindirs(sm, 1 << mdc, (1 << mdc) | (1 << mdio))
        host.set_enabled(1 << sm)

    def _transfer(self, phy, reg, command):
        if not 0 <= phy < 32 or not 0 <= reg < 32:
            raise ValueError("PHY and register addresses must fit in five bits")
        word = command | (phy << 23) | (reg << 18)
        # Bit 31 is the read flag. The first start bit is always zero.
        self.host.put_blocking(self.sm, word ^ (0x7fffffff if self.open_drain else 0))
        return self.host.get_blocking(self.sm)

    def write(self, phy, reg, value):
        """Return after the idle clock. Writes have no acknowledgement."""
        if not 0 <= value <= 0xFFFF:
            raise ValueError("expected a 16-bit register value")
        self._transfer(phy, reg, (0b0101 << 28) | (0b10 << 16) | value)

    def read(self, phy, reg):
        """Return the register, or raise OSError if the PHY did not answer."""
        reply = self._transfer(phy, reg, 0b1110 << 28)
        if reply & 0x10000:
            raise OSError("no MDIO turnaround zero")
        return reply & 0xFFFF

    def _address45(self, port, device, register):
        if not 0 <= register <= 0xffff:
            raise ValueError("expected a 16-bit register address")
        self._transfer(port, device, (2 << 16) | register)  # ST=00, OP=00

    def write45(self, port, device, register, value):
        """Clause 45 address cycle followed by a write to the same MMD."""
        if not 0 <= value <= 0xffff:
            raise ValueError("expected a 16-bit register value")
        self._address45(port, device, register)
        self._transfer(port, device, (1 << 28) | (2 << 16) | value)

    def read45(self, port, device, register):
        """Clause 45 address cycle followed by a read without increment."""
        self._address45(port, device, register)
        reply = self._transfer(port, device, 0b1011 << 28)
        if reply & 0x10000:
            raise OSError("no MDIO turnaround zero")
        return reply & 0xffff
