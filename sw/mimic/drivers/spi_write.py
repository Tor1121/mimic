"""Write-only SPI packets with a continuous select across FIFO refills."""
from ..host import SMConfig


class SPIWriter:
    def __init__(self, host, sm, programs, mosi, clock, mode=0, clkdiv=1):
        """Pass the assembled spi_write.pio programs. CS# follows clock on
        the next pad. Leave CS# unconnected for a clock-only LED string.
        SCK within a byte runs at chip clock / (4 * clkdiv).
        """
        self.host, self.sm = host, sm
        prog = programs["spi_write%d" % mode]
        mask = (1 << mosi) | (3 << clock)
        host.load_program(prog, sm)
        cfg = SMConfig.for_program(prog)
        cfg.set_sideset_pins(clock).set_out_pins(mosi, 1)
        cfg.set_clkdiv(clkdiv).set_out_shift(False, False, 32)
        host.sm_init(sm, cfg)
        host.sm_set_pins(sm, (3 if mode == 3 else 2) << clock, mask)
        host.sm_set_pindirs(sm, mask, mask)
        host.set_enabled(1 << sm)

    def write(self, data):
        """Block through the rising edge of CS#. A late refill stretches
        the idle part of SCK between bytes with CS# still asserted.
        """
        data = bytes(data)
        if not data:
            raise ValueError("empty SPI packet")
        self.host.put_blocking(self.sm, len(data) - 1)
        for byte in data:
            self.host.put_blocking(self.sm, byte << 24)
        self.host.get_blocking(self.sm)
