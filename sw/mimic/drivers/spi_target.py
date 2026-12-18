"""SPI target (mode 0): host driver for sw/examples/spi_target.pio. One
machine. The chip is the device; a controller elsewhere drives chip select,
clock and MOSI."""
from ..host import SMConfig


class SpiTarget:
    def __init__(self, host, sm, prog, mosi, miso, quiet_log2=4):
        """mosi: the pad of MOSI; SCK is the next pad and chip select the
        one after. miso: the pad we answer on. quiet_log2: the watchdog
        looks at chip select whenever the clock has not moved for
        2**quiet_log2 clocks. That is harmless while a transfer goes on,
        however slow its clock, so the time can be short; chip select must
        stay high for that long and eight clocks more (24 with the default)
        between two transfers, or the end of the first is not noticed."""
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(mosi).set_jmp_pin(mosi + 2).set_out_pins(miso, 1).set_set_pins(miso, 1)
        c.set_in_shift(False, True, 8).set_out_shift(False, False, 32).set_clkdiv_int_frac(1)
        c.set_watchdog(prog.public["check"], quiet_log2)
        host.sm_init(sm, c)
        host.set_enabled(1 << sm)

    _capture = None

    def buffer(self, replies, count):
        """Preload replies and reserve count incoming bytes in the store.
        Arm on an idle bus, give both streams exclusive use during traffic
        and call received() after the transaction to reclaim the queues.
        """
        from ._capture import Capture
        if self._capture is not None:
            raise RuntimeError("finish the previous capture first")
        data = bytes(replies)
        self._capture = Capture(self.host, self.sm, count, self.sm, data)

    def queue(self, data):
        """Bytes to answer with, in order (the TX FIFO holds four)."""
        if self._capture is not None:
            raise RuntimeError("replies already buffered")
        for b in bytes(data):
            self.host.put(self.sm, b << 24)

    def received(self):
        """The bytes the controller has sent so far."""
        if self._capture is not None:
            capture, self._capture = self._capture, None
            return bytes(w & 255 for w in capture.finish())
        out = bytearray()
        while not self.host.rx_empty(self.sm):
            out.append(self.host.get(self.sm) & 0xFF)
        return bytes(out)
