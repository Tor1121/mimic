"""A 32-byte window on a small Z80 bus. One machine, no host during cycles.

D0..7 on the bidirectional pads, /MREQ, /RD and /WR on 8..10, A0..4
on 11..15. Thus the shared SPI chip select is low only for a memory
cycle. A single /RD pulse cannot clock a host transaction. Hand the
input pads over with all three strobes high after programming.
"""
from .. import isa
from .. import regs as R
from ..host import SMConfig
from ..program import Program

START, DISCARD, POLL, WRITE, RELEASE = 7, 16, 17, 21, 28


def _program(banked=False):
    start = isa.encode_jmp(isa.JMP_ALWAYS, START)
    # Banked reads load data before enabling the pins. This costs one
    # clock at the sampling point. The original profile enables early.
    enable = isa.encode_mov(isa.MOVD_PINDIRS, isa.MOV_OP_INVERT, isa.SRC_NULL)
    read = [isa.encode_pull(), isa.encode_out(isa.OUT_PINS, 8)]
    read.insert(2 if banked else 0, enable)
    # On a write X has already been copied to OSR. Reuse it for A0..4
    # when Y must retain the bank across cycles.
    bank = isa.SRC_Y if banked else isa.SRC_NULL
    return Program("z80_ram", [
        # OUT PC dispatches on /WR, /RD, /MREQ in descending order.
        start, start,
        isa.encode_jmp(isa.JMP_ALWAYS, WRITE),         # 010
        start, start, start,
        isa.encode_jmp(isa.JMP_ALWAYS, POLL),          # 110 refresh or write pending

        # Prime the shift count for a single-tick read request. Look
        # up at /MREQ, even on writes and refresh, to save the tick
        # that testing /RD first would cost. Discard those two replies.
        isa.encode_in(bank, 11),                     # 7
        isa.encode_wait(0, isa.WAIT_GPIO, 8),
        isa.encode_in(isa.SRC_PINS, 5),               # autopush
        isa.encode_jmp(isa.JMP_PIN, DISCARD),          # /RD high
        *read,
        isa.encode_wait(1, isa.WAIT_GPIO, 8),
        isa.encode_mov(isa.MOVD_PINDIRS, isa.MOV_OP_NONE, isa.SRC_NULL),

        # At four clocks per half T state the first sample then
        # coincides with /WR instead of missing it by two ticks.
        isa.encode_pull(ds=2),                        # 16
        isa.encode_mov(isa.MOVD_X, isa.MOV_OP_NONE, isa.SRC_PINS),
        isa.encode_mov(isa.MOVD_OSR, isa.MOV_OP_NONE, isa.SRC_X),
        isa.encode_out(isa.OUT_NULL, 29),
        isa.encode_out(isa.OUT_PC, 3),

        # Address, strobes and data all came from one sample. Move
        # the byte to the bottom of OSR, then form a write command.
        isa.encode_mov(isa.MOVD_OSR, isa.MOV_OP_NONE, isa.SRC_X),  # 21
        isa.encode_out(isa.OUT_X if banked else isa.OUT_Y, 5),
        isa.encode_out(isa.OUT_NULL, 16),
        isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_INVERT, isa.SRC_NULL),
        isa.encode_in(bank, 5),
        isa.encode_in(isa.SRC_X if banked else isa.SRC_Y, 5),
        isa.encode_in(isa.SRC_OSR, 16),               # flag in bit 26
        isa.encode_wait(1, isa.WAIT_GPIO, 8),
        start,
    ], wrap_target=START, wrap=15)


class Z80Ram:
    """Use the low byte of store words 0..31. Upper bytes are scratch.
    At 40 MHz, tested against the held-out bus through 5 MHz (four
    chip clocks per half T state). A read asserts /RD and /MREQ
    together. Data are valid nine clocks later and released four
    clocks after /MREQ rises. On writes, /WR arrives a T state after
    /MREQ and the data must hold throughout /WR. Use the normal input
    synchronisers and no pad inversion.

    With banked=True load 1..32 banks, initially bank zero. On a
    read the pads stay released until the tenth clock, when the
    requested byte is already in the latches. Allow a longer read.

    Keep the core bus and other store clients idle during memory access.
    Disconnect the processor before returning to SPI. Call stop() first
    when reclaiming the port, as SPI can look like a memory read.
    """
    def __init__(self, host, content, sm=0, banked=False):
        if not 0 <= sm < host.n_sm:
            raise ValueError("no such machine")
        if not 32 <= len(content) <= (1024 if banked else 32) or len(content) % 32:
            raise ValueError("need whole 32-byte banks")
        if any(not 0 <= b <= 255 for b in content):
            raise ValueError("invalid byte")
        self.banks = len(content) // 32 if banked else 0
        self.host, self.sm = host, sm
        host.set_enabled(1 << sm, False)
        host.sm_set_pindirs(sm, 0, 255)
        host.bus.write(R.STORE_PTR, 0)
        for b in content:
            host.bus.write(R.STORE_DATA, b)
        p = _program(banked)
        host.load_program(p, sm)
        c = SMConfig.for_program(p)
        c.set_in_pins(11).set_out_pins(0, 8).set_jmp_pin(9)
        c.set_in_shift(False, True, 16).set_out_shift(True, False, 32)
        host.sm_init(sm, c, initial_pc=RELEASE)
        if banked:
            host.sm_exec(sm, isa.encode_set(isa.SET_Y, 0))
        host.bus.write(R.STREAM_RX, (1 << 31) | (1 << R.STREAM_LOOK_LSB) |
                       (sm << 28) | (1 << R.STREAM_WRITES_LSB))
        host.set_enabled(1 << sm)

    def select_bank(self, bank):
        """With the CPU disconnected and strobes high, map one 32-byte bank."""
        if not 0 <= bank < self.banks:
            raise ValueError("bank outside the loaded image")
        host, sm = self.host, self.sm
        host.bus.idle(16)
        host.set_enabled(1 << sm, False)
        # The current WAIT has already shifted the old bank into ISR.
        host.sm_restart(1 << sm)
        host.sm_exec(sm, isa.encode_set(isa.SET_Y, bank))
        host.sm_exec(sm, isa.encode_jmp(isa.JMP_ALWAYS, START))
        host.set_enabled(1 << sm)

    def stop(self):
        self.host.set_enabled(1 << self.sm, False)
        self.host.bus.idle(8)
        self.host.bus.write(R.STREAM_RX, 0)
        self.host.sm_set_pindirs(self.sm, 0, 255)
