"""Tridonic DSI logic interface. The bus needs an external line driver."""
from mimic.host import SMConfig


class DsiTx:
    def __init__(self, host, sm, prog, pin, clk_hz=40_000_000):
        self.host, self.sm = host, sm
        cfg = SMConfig.for_program(prog)
        cfg.set_set_pins(pin, 1).set_out_pins(pin, 1)
        cfg.set_out_shift(False, False, 8).set_fifo_join("tx").set_host_width(8)
        cfg.set_clkdiv(clk_hz / (1200 * 4))
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
        host.sm_set_pins(sm, 0, 1 << pin)
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def send(self, level):
        """Queue one dim value, 0 for standby through 255 for full power."""
        if not 0 <= level <= 255:
            raise ValueError("DSI level must be a byte")
        self.host.put_blocking(self.sm, level)


class DsiRx:
    """Receive dim commands on a logic input, initially idle low."""

    def __init__(self, host, sm, prog, pin, clk_hz=40_000_000):
        self.host, self.sm = host, sm
        cfg = SMConfig.for_program(prog)
        cfg.set_in_pins(pin).set_jmp_pin(pin)
        cfg.set_in_shift(False, False, 32).set_fifo_join("rx").set_host_width(8)
        cfg.set_watchdog(prog.public["abort"], 4)
        cfg.set_clkdiv(clk_hz / (1200 * 16))
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
        host.set_enabled(1 << sm)

    def poll(self):
        """Drain received bytes. Read at least once per eight frames."""
        levels = []
        while not self.host.rx_empty(self.sm):
            levels.append(self.host.get(self.sm))
        return levels


class DsiFeedback:
    """Optional ballast sink control. Assert request for a lamp fault,
    except on PCA Excel DC where it means the lamp is OK. The analogue
    front end must inhibit the sink outside the reverse channel window.
    """

    PERIOD_US = {"pc_a": 850, "excel_ac": 0, "excel_dc": 500_000, "one4all": 600}

    def __init__(self, host, sm, prog, request, sink, mode, clk_hz=40_000_000):
        period = self.PERIOD_US[mode]
        cfg = SMConfig.for_program(prog)
        cfg.set_in_pins(request).set_jmp_pin(request).set_sideset_pins(sink)
        cfg.set_clkdiv(clk_hz * period / (1_000_000 * 1024) if period else 1)
        host.load_program(prog, sm)
        host.sm_init(sm, cfg, initial_pc=0 if period else prog.public["steady"])
        host.sm_set_pins(sm, 0, 1 << sink)
        host.sm_set_pindirs(sm, 1 << sink, 1 << sink)
        host.set_enabled(1 << sm)
