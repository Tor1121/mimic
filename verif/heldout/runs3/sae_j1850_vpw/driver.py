"""Normal VPW messages without IFR. Use one role at a time (shared CRC).

Pin 14 out drives a transceiver's active-high transmit input. Pin 14 in
senses the resolved bus, also active high, including our own transmission.
"""
from mimic import regs as R
from mimic.host import SMConfig


def _config(host, sm, prog, pin, speed, clk_hz, tick_hz):
    if speed not in (1, 4):
        raise ValueError("select 1x or 4x")
    host.set_enabled(1 << sm, False)
    host.load_program(prog, sm)
    host.crc_config(0, 8, 0x1D, residue=0xC4, init_ones=True, send_inverted=True)
    cfg = SMConfig.for_program(prog)
    cfg.set_set_pins(24, 3).set_crc().set_jmp_pin(pin)
    return cfg.set_clkdiv(clk_hz / (speed * tick_hz))


class Transmitter:
    """One frame at a time. IRQ 0 = sent, IRQ 1 = lost arbitration."""

    def __init__(self, host, prog, sm=0, pin=14, speed=1, clk_hz=40e6):
        self.host, self.sm = host, sm
        self.cfg = _config(host, sm, prog, pin, speed, clk_hz, 250_000)
        self.cfg.set_sideset_pins(pin).set_out_shift(False, True, 32).set_fifo_join("tx")
        host.sm_set_pins(sm, 0, 1 << pin)
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        self.pending = False

    def result(self):
        """None while waiting for idle or sending, True on success, False on loss."""
        flags = self.host.bus.read(R.IRQ) & 3
        if not flags:
            return None
        self.pending = False
        return flags == 1

    def send(self, header, data):
        """Preload the whole message. The chip waits for idle and adds the CRC."""
        if len(header) not in (1, 3) or not 1 <= len(data) <= 12:
            raise ValueError("expected a 1- or 3-byte header and 1..12 data bytes")
        if self.pending and self.result() is None:
            raise RuntimeError("transmission in progress")
        frame = bytes(header) + bytes(data)
        host, sm = self.host, self.sm
        # Disable before clearing IRQ WAIT. Flush unused words even after a loss.
        host.sm_init(sm, self.cfg)
        host.bus.write(R.IRQ, 3)
        host.put(sm, 4 * len(frame) - 1)
        for i in range(0, len(frame), 4):
            host.put(sm, int.from_bytes(frame[i:i + 4].ljust(4, b'\0'), "big"))
        self.pending = True
        host.set_enabled(1 << sm)


class Receiver:
    """Continuously collect frames. Poll before the eight-word FIFO fills."""

    def __init__(self, host, prog, sm=0, pin=14, speed=1, clk_hz=40e6):
        self.host, self.sm = host, sm
        cfg = _config(host, sm, prog, pin, speed, clk_hz, 500_000)
        cfg.set_in_pins(24).set_in_shift(False, True, 8).set_fifo_join("rx")
        host.sm_init(sm, cfg)
        self.buf = bytearray()
        host.set_enabled(1 << sm)

    def poll(self):
        """Return (header + data, CRC valid) for each frame that ended."""
        frames = []
        while not self.host.rx_empty(self.sm):
            word = self.host.get(self.sm)
            if word & 0x100:
                frames.append((bytes(self.buf[:-1]), bool(word & 1)))
                self.buf.clear()
            else:
                self.buf.append(word)
        return frames
