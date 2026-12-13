"""MDIO Clause 22 controller for sw/examples/mdio.pio.

    bus = Mdio(host, sm, progs["mdio"], mdc, mdio, clk_hz)
    bus.write(1, 0, 0x1200)
    status = bus.read(1, 1)
"""
from ..host import SMConfig


class Mdio:
    """MDC runs at 1 MHz. MDIO needs a bidirectional pad and a pull-up."""

    def __init__(self, host, sm, prog, mdc, mdio, clk_hz):
        if not 0 <= mdio < 8 or not 0 <= mdc < 16 or mdc == mdio:
            raise ValueError("use distinct pads, MDIO on 0..7")
        self.host, self.sm = host, sm
        c = SMConfig.for_program(prog)
        c.set_sideset_pins(mdc).set_set_pins(mdio, 1).set_out_pins(mdio, 1).set_in_pins(mdio)
        c.set_out_shift(False, False, 32).set_in_shift(False, False, 32)
        c.set_clkdiv(clk_hz / 8_000_000)
        host.load_program(prog, sm)
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, 1 << mdc)
        host.sm_set_pindirs(sm, 1 << mdc, (1 << mdc) | (1 << mdio))
        host.set_enabled(1 << sm)

    def _transfer(self, phy, reg, command):
        if not 0 <= phy < 32 or not 0 <= reg < 32:
            raise ValueError("PHY and register addresses must fit in five bits")
        self.host.put_blocking(self.sm, command | (phy << 23) | (reg << 18))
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
