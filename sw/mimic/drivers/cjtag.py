"""A two-wire OScan1 target with IDCODE and BYPASS.

    target = CjtagTarget(host, tckc=0, tmsc=1, idcode=0x12345679)
    # The probe connects and scans. No host service between bits.
    target.stop()

The probe drives nTDI and TMS. The target drives TDO on the third
clock of each group. A WAIT on each edge lets the probe change speed
or pause in either phase. A keeper is external to the chip.
"""

from .. import isa
from .. import regs as R
from ..host import SMConfig
from ..program import Program
from . import jtag_store as tap


# Each lookup consumes the old state, instruction, nTDI and TMS. Its
# answer holds six new state bits, a continuation and one serial bit.
SHIFT, OUTPUT = 11, 30


def _state(state, ir):
    # A single JMP !X after releasing the line recognizes the one
    # state that has to load a fresh 32-bit IDCODE.
    return ((state ^ tap.CAPTURE_DR) << 2) | (ir ^ tap.IDCODE)


def _entry(address):
    state = (address >> 4) ^ tap.CAPTURE_DR
    ir = ((address >> 2) & 3) ^ tap.IDCODE
    tdi, tms = 1 ^ ((address >> 1) & 1), address & 1
    dest = tap.NEXT[state][tms]
    action, bit = OUTPUT, 1
    if dest == tap.RESET or state == tap.CAPTURE_IR:
        ir = tap.IDCODE
    elif state == tap.SHIFT_IR:
        bit, ir = ir & 1, (tdi << 1) | (ir >> 1)
    elif state == tap.CAPTURE_DR and ir != tap.IDCODE:
        ir = 0
    elif state == tap.SHIFT_DR:
        if ir == tap.IDCODE:
            action, bit = SHIFT, tdi           # Y supplies TDO
        else:
            bit, ir = ir & 1, 3 * tdi          # BYPASS encodes its bit as 00 or 11
    # Leave a one in the OSR after OUT PINS. Its complement lets
    # the capture path address word 1022 in a single instruction.
    return _state(dest, ir) | (action << 6) | (bit << 11) | (1 << 12)


def _select(tck):
    high = isa.encode_wait(1, isa.WAIT_GPIO, tck)
    low = isa.encode_wait(0, isa.WAIT_GPIO, tck)
    up = isa.encode_wait(1, isa.WAIT_PIN, 0)
    down = isa.encode_wait(0, isa.WAIT_PIN, 0)
    words = [
        isa.encode_pull(),                                    # OAC, EC and check
        isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR),
        high,
        isa.encode_set(isa.SET_X, 4),
        down, up,                                             # 4  reset escape
        isa.encode_jmp(isa.JMP_X_DEC, 4),
        isa.encode_set(isa.SET_X, 23),
        low, high,                                            # 8  24 reset clocks
        isa.encode_jmp(isa.JMP_PIN, 12),
        isa.encode_jmp(isa.JMP_ALWAYS, 30),
        isa.encode_jmp(isa.JMP_X_DEC, 8),
        low, high,
        isa.encode_jmp(isa.JMP_PIN, 30),                      # enter Idle
        isa.encode_set(isa.SET_X, 2),
        up, down,                                             # 17 selection
        isa.encode_jmp(isa.JMP_X_DEC, 17),
        up,                                                   # seventh transition
        isa.encode_set(isa.SET_X, 11),
        low, high,                                            # 22 activation
        isa.encode_in(isa.SRC_PINS, 1),
        isa.encode_jmp(isa.JMP_X_DEC, 22),
        isa.encode_mov(isa.MOVD_X, isa.MOV_OP_NONE, isa.SRC_ISR),
        isa.encode_jmp(isa.JMP_X_NE_Y, 30),
        isa.encode_irq(False, False, 0),                      # wake the target
        isa.encode_jmp(isa.JMP_ALWAYS, 29),
        isa.encode_irq(False, False, 1),                      # wrong reset or activation
        isa.encode_jmp(isa.JMP_ALWAYS, 29),
    ]
    return Program("cjtag_select", words, wrap=31)


def _scan(tck):
    high = isa.encode_wait(1, isa.WAIT_GPIO, tck)
    low = isa.encode_wait(0, isa.WAIT_GPIO, tck)
    sample = isa.encode_in(isa.SRC_PINS, 1)
    save_y = isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_ISR)
    copy_y = isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_Y)
    words = [
        isa.encode_wait(1, isa.WAIT_IRQ, 0),                  # once, after selection
        low, high, sample,                                    # 1  nTDI
        low, high, sample,                                    # 4  TMS
        isa.encode_push(),
        isa.encode_pull(),
        isa.encode_out(isa.OUT_X, 6),
        isa.encode_out(isa.OUT_PC, 5),
        copy_y,                                               # 11 SHIFT
        isa.encode_in(isa.SRC_OSR, 1),                        # append TDI
        # MOV observes the one-pad OUT window. Stage the top bit
        # directly instead of copying Y to OSR first.
        isa.encode_mov(isa.MOVD_PINS, isa.MOV_OP_REVERSE, isa.SRC_Y),
        save_y,
        low,                                                  # 15 wait for TDO
        # Side-set applies on the first stalled tick. Drive during
        # the low phase, release as soon as the rise has propagated.
        isa.encode_wait(1, isa.WAIT_GPIO, tck, ds=0b11000),
        isa.encode_jmp(isa.JMP_NOT_X, 19, ds=0b10000),
        isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_X),
        # Load between the TDO and nTDI samples, while no pin is
        # driven. This keeps the two extra lookups off the reply path.
        isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_INVERT, isa.SRC_NULL),
        isa.encode_push(),                                    # word 1023
        isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_INVERT, isa.SRC_OSR),
        isa.encode_push(),                                    # word 1022
        isa.encode_pull(),
        isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR),
        isa.encode_pull(),
        copy_y,
        isa.encode_in(isa.SRC_OSR, 16),
        save_y,
        isa.encode_jmp(isa.JMP_ALWAYS, 18),
        isa.encode_out(isa.OUT_PINS, 1),                      # 30 IR, BYPASS, other clocks
        isa.encode_jmp(isa.JMP_ALWAYS, 15),
    ]
    return Program("cjtag_scan", words, wrap_target=1, wrap=18, sideset_size=2,
                   sideset_opt=True, sideset_pindirs=True)


class CjtagTarget:
    """One short connect, starting with TCKC low and TMSC high. Give
    each TCKC level at least 10 chip clocks. Hold nTDI and TMS from
    falling edge to falling edge. Release TMSC for the whole TDO slot.
    During the reset and selection escapes keep TCKC high and allow
    at least five chip clocks between TMSC changes.

    Machines 0 and 1, IRQs 0 and 1, store words 0..255 and 1022..1023, and
    the lookup port are reserved. Leave the host and other store users
    idle until done. The two-bit IR selects IDCODE on 01 and BYPASS
    otherwise. This is a single TAP. No debug instructions, multidrop,
    escape timing checks or reactivation without reinitialising.
    """

    def __init__(self, host, tckc, tmsc, idcode):
        if not 0 <= tckc < 16 or not 0 <= tmsc < R.N_OE or tckc == tmsc:
            raise ValueError("need distinct clock and data pads with TMSC bidirectional")
        if not 0 < idcode < (1 << 32) or not idcode & 1:
            raise ValueError("IDCODE must be a 32-bit word with bit zero set")
        if host.n_sm < 2:
            raise ValueError("need two machines")
        self.host, self.tmsc = host, tmsc
        host.set_enabled(3, False)
        host.sm_set_pindirs(1, 0, 1 << tmsc)
        host.bus.write(R.IRQ, 3)
        # Shift Y to the left, so store the first ID bit at the top.
        number = 0
        for _ in range(32):
            number = (number << 1) | (idcode & 1)
            idcode >>= 1
        host.bus.write(R.STORE_PTR, 1022)       # the second write wraps to word 0
        host.bus.write(R.STORE_DATA, number & 0xffff)
        host.bus.write(R.STORE_DATA, number >> 16)
        for address in range(256):
            host.bus.write(R.STORE_DATA, _entry(address))

        for sm, prog in enumerate((_select(tckc), _scan(tckc))):
            host.load_program(prog, sm)
            c = SMConfig.for_program(prog)
            c.set_in_pins(tmsc).set_jmp_pin(tmsc).set_in_shift(False, False, 32)
            if sm:
                c.set_sideset_pins(tmsc).set_out_pins(tmsc, 1).set_out_shift(True, False, 32)
            host.sm_init(sm, c)
        host.put(0, 0b0011_0001_0000)
        host.sm_exec(1, isa.encode_set(isa.SET_X, _state(tap.IDLE, tap.IDCODE)))
        host.sm_exec(1, isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_X))
        host.bus.write(R.STREAM_RX, (1 << 31) | (1 << R.STREAM_LOOK_LSB) | (1 << 28))
        host.set_enabled(3)

    def stop(self):
        self.host.set_enabled(3, False)
        self.host.bus.write(R.STREAM_RX, 0)
        self.host.sm_set_pindirs(1, 0, 1 << self.tmsc)
        self.host.bus.write(R.IRQ, 3)
