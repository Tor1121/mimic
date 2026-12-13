"""HX711 load cell ADC host for hx711.pio. Connect DOUT and PD_SCK."""
from ..host import SMConfig


class Hx711:
    def __init__(self, host, sm, prog, dout, clock, clk_hz, watchdog_log2=21):
        """Wait up to 2**watchdog_log2 ticks for ready. The default
        permits 524 ms, covering the nominal 400 ms settling at 10 SPS.
        """
        if not 0 <= watchdog_log2 <= 23:
            raise ValueError("watchdog_log2 must be 0 to 23")
        if not (0 <= dout < 16 and 0 <= clock < 16 and dout != clock):
            raise ValueError("choose two distinct pads (0 to 15)")
        self.host, self.sm = host, sm
        c = SMConfig.for_program(prog)
        c.set_in_pins(dout).set_sideset_pins(clock)
        c.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        c.set_clkdiv(clk_hz / 4e6)
        c.set_watchdog(prog.public["timeout"], watchdog_log2)
        # Bound host polls even with a fractional divider. Allow a full
        # transfer after the longest possible wait for DOUT.
        clocks_per_tick = int(clk_hz / 4e6) + 1
        self.poll_limit = ((1 << watchdog_log2) + 512) * clocks_per_tick
        host.load_program(prog, sm)
        host.sm_init(sm, c, initial_pc=prog.public["start"])
        host.sm_set_pins(sm, 0, 1 << clock)
        host.sm_set_pindirs(sm, 1 << clock, (1 << dout) | (1 << clock))
        host.set_enabled(1 << sm)

    def read(self, next_gain=128):
        """Return the current signed count. Select A/128, B/32 or A/64
        for the NEXT conversion. Allow settling time after a change.
        """
        if next_gain not in (128, 32, 64):
            raise ValueError("gain must be 128, 32 or 64")
        self.host.put_blocking(self.sm, (128, 32, 64).index(next_gain))
        word = self.host.get_blocking(self.sm, timeout=self.poll_limit)
        if word == 0xFFFFFFFF:
            raise TimeoutError("HX711 did not become ready")
        return word - (1 << 24) if word & (1 << 23) else word
