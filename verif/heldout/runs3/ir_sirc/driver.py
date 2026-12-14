"""Sony SIRC. Supply the corresponding assembled program to each driver."""

from mimic.host import SMConfig


class SircTx:
    """Outputs on adjacent pads, LED driver first, then envelope."""

    def __init__(self, host, sm, prog, pin=12, clk_hz=40_000_000):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        cfg = SMConfig.for_program(prog)
        cfg.set_set_pins(pin, 2).set_out_shift(True, False, 32)
        cfg.set_clkdiv(clk_hz / 160_000)
        host.sm_init(sm, cfg)
        host.sm_set_pins(sm, 0, 3 << pin)
        host.sm_set_pindirs(sm, 3 << pin, 3 << pin)
        host.set_enabled(1 << sm)

    def send(self, bits, command, address, extended=None):
        """Queue one frame. Queue the same fields again for each held-key repeat."""
        if bits not in (12, 15, 20) or not 0 <= command < 128:
            raise ValueError("expected 12, 15 or 20 bits and a 7-bit command")
        if not 0 <= address < (256 if bits == 15 else 32):
            raise ValueError("address out of range")
        data = command | (address << 7)
        if bits == 20:
            if extended is None or not 0 <= extended < 256:
                raise ValueError("20-bit frames require an 8-bit extension")
            data |= extended << 12
        elif extended is not None:
            raise ValueError("only 20-bit frames have an extension")

        # 45 ms = 75 units. Four for the leader, one space before each
        # bit, and one or two for its burst. The rest follows the last bit.
        silence = 75 - 4 - 2 * bits - bin(data).count("1")
        word = (((1 << bits) | data) << 6) | (silence - 2)
        self.host.put_blocking(self.sm, word)


class SircRx:
    """Input from an active-high demodulator."""

    def __init__(self, host, sm, prog, pin=9, clk_hz=40_000_000):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        cfg = SMConfig.for_program(prog)
        cfg.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(True, False, 32)
        cfg.set_clkdiv(clk_hz / 20_000).set_watchdog(prog.public["timeout"], 8)
        host.sm_init(sm, cfg)
        host.set_enabled(1 << sm)

    def poll(self):
        """Return (bits, command, address, extended) per frame, None for bad lengths."""
        frames = []
        while not self.host.rx_empty(self.sm):
            word = self.host.get(self.sm)
            # The lowest set bit is the marker shifted in before the command.
            bits = 31
            while bits and not (word & 1):
                word >>= 1
                bits -= 1
            if bits not in (12, 15, 20):
                frames.append(None)
                continue
            data = word >> 1
            address = (data >> 7) & (255 if bits == 15 else 31)
            frames.append((bits, data & 127, address, data >> 12 if bits == 20 else None))
        return frames
