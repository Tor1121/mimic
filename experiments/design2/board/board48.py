"""Monday's 48 MHz image. Run on the Pico after KEY0. See ../bench.md."""
import pico_fpga
from mimic import regs as R


def link():
    """Check both SPI and the new receiver register before plugging in."""
    h = pico_fpga.connect(clk_hz=48000000, spi_hz=1000000)
    for _ in range(3):
        value = h.bus.read(R.ID)
        print("%08X" % value)
        if value != R.ID_VALUE:
            raise RuntimeError("Check SPI and reset")
    # Exercise the new register with the line coder off. A successful ID
    # read alone cannot distinguish this image from the 40 MHz control.
    h.clear()
    h.manchester_rx_clock(48, follow=True)
    print("MRX_CLOCK", h.bus.read(R.MRX_CLOCK))
    return h
