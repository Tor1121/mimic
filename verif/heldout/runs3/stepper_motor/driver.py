"""Drive an awake, enabled DRV8825 from a 40 MHz Mimic.

Pads 0..4 are STEP, DIR, MODE0, MODE1, MODE2. Reserve the TX stream
and store from word 0. Each move is (signed pulse count, microsteps
per full step, period in 250 ns ticks). Positive follows TI Table 2.
"""
from mimic import regs
from mimic.host import SMConfig


# SLVSA73F Table 1, MODE2:0. Use 101 for 1/32 (110 and 111 also work).
MODE = {1: 0, 2: 1, 4: 2, 8: 3, 16: 4, 32: 5}


def encode(moves):
    words = []
    for count, division, period in moves:
        if not isinstance(count, int) or not 1 <= abs(count) <= 4096:
            raise ValueError("need 1..4096 pulses in either direction")
        if division not in MODE:
            raise ValueError("unsupported microstep division")
        if not isinstance(period, int) or not 16 <= period <= 16 + 0xffff:
            raise ValueError("period must be 16..65551 ticks")
        controls = (MODE[division] << 1) | (count > 0)
        words.extend([((abs(count) - 1) << 4) | controls, period - 16])
    # STREAM_TX with identical start and end addresses means empty.
    if not 1 <= len(words) < 1024:
        raise ValueError("need 1..511 moves")
    return words


class Stepper:
    def __init__(self, host, sm, prog):
        self.host, self.sm = host, sm
        self.fetch = prog.public["fetch"]
        host.load_program(prog, sm)
        cfg = SMConfig.for_program(prog)
        cfg.set_sideset_pins(0).set_out_pins(1, 4)
        cfg.set_out_shift(True, False, 32).set_clkdiv(10)
        host.sm_init(sm, cfg)
        host.sm_set_pins(sm, 0, 0x1f)
        host.sm_set_pindirs(sm, 0x1f, 0x1f)
        host.set_enabled(1 << sm)

    def idle(self):
        """All pulses and their low-delay loops finished, including queued runs."""
        if self.host.stream_left()[1] or not self.host.tx_empty(self.sm):
            return False
        pc = self.host.bus.read(regs.sm_reg(self.sm, regs.SM_ADDR))
        return pc in (0, self.fetch)  # initial low or waiting for a new run

    def start(self, moves):
        """Start a batch. The period applies from each rise to the next,
        including across moves. STEP stays low between batches.
        """
        if not self.idle():
            raise RuntimeError("previous batch still running")
        words = encode(moves)
        self.host.store_write(0, words)
        self.host.stream_tx(self.sm, 0, len(words))
