"""Return the complete frame and CRC flag with defined SPI read-ahead."""
from mimic import isa, regs as R
from mimic.drivers.ethernet import StoreEthernet
from mimic.program import Program


def with_guard(p):
    # A blocking push clears the input shift register. After publishing
    # the CRC verdict and turning off the CRC, push that zero too.
    last = [isa.encode_push(), isa.encode_set(isa.SET_PINS, 0)]
    if (p.instructions[-2:] != last or p.wrap != len(p.instructions) - 1
            or p.wrap >= 31 or p.sideset_size):
        raise ValueError("expected the store receiver ending in push and set pins, 0")
    return Program(p.name, p.instructions + [isa.encode_push()], origin=p.origin,
                   wrap_target=p.wrap_target, wrap=p.wrap + 1, public=p.public,
                   pio_version=p.pio_version)


class GuardedEthernet(StoreEthernet):
    """As StoreEthernet, with one more instruction and store words 0..761."""

    WORDS = StoreEthernet.WORDS + 1

    def __init__(self, host, tx_progs, rx_progs, td, rd, pulse_log2=18):
        rx = with_guard(rx_progs[self.RX_PROGRAM])
        super().__init__(host, tx_progs, {self.RX_PROGRAM: rx}, td, rd, pulse_log2)

    def _received_bits(self):
        n = super()._received_bits()
        if n is None:
            return None
        # Seeing the receiver park does not mean the stream has drained
        # its FIFO. Keep it running until the zero reaches the SRAM.
        end = n // 16 + 3
        if (self.host.bus.read(R.STREAM_RX) & 0x3ff) < end:
            return None
        return n
