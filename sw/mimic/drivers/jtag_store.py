"""A JTAG target with IDCODE and BYPASS, using one machine and the store.

    tap = JtagStoreTarget(host, sm=0, tdi=0, tdo=2, tck=3, idcode=0x12345679)
    # Leave the host idle during the scans.
    tap.stop()

The instruction register has two bits. 01 selects the 32-bit IDCODE
register (also selected by reset). All other instructions select the
one-bit bypass register. This is enough to scan a chain and shift data
through either register. There is no boundary scan or debug interface.
"""
from .. import isa
from .. import regs as R
from ..host import SMConfig
from ..program import Program

# In X, four bits for the TAP state and two for the instruction. During
# an IR scan only the shifting copy is needed. The path back to any DR
# operation passes through Update-IR or reset. In bypass, use 00 and 11
# as two codes for the same instruction to hold the bit in the register.
(EXIT1_DR, RESET, IDLE, SELECT_DR, CAPTURE_DR, SHIFT_DR, PAUSE_DR, EXIT2_DR,
 UPDATE_DR, SELECT_IR, CAPTURE_IR, SHIFT_IR, EXIT1_IR, PAUSE_IR, EXIT2_IR, UPDATE_IR) = range(16)
NEXT = (
    (PAUSE_DR, UPDATE_DR), (IDLE, RESET), (IDLE, SELECT_DR), (CAPTURE_DR, SELECT_IR),
    (SHIFT_DR, EXIT1_DR), (SHIFT_DR, EXIT1_DR), (PAUSE_DR, EXIT2_DR), (SHIFT_DR, UPDATE_DR),
    (IDLE, SELECT_DR), (CAPTURE_IR, RESET), (SHIFT_IR, EXIT1_IR), (SHIFT_IR, EXIT1_IR),
    (PAUSE_IR, UPDATE_IR), (PAUSE_IR, EXIT2_IR), (SHIFT_IR, UPDATE_IR), (IDLE, SELECT_DR),
)
IDCODE = 1
# Entry points in the program below. The two continuations of SHIFT
# must fit the four bits left in the store word after taking TDI.
RESUME, DRIVE, RELEASE, SHIFT, LOAD = 6, 7, 11, 14, 19


def _entry(state, ir, tms, tdi):
    dest = NEXT[state][tms]
    if dest == RESET or state == CAPTURE_IR:
        ir = IDCODE                              # mandatory capture pattern 01
    elif state == SHIFT_IR:
        ir = (tdi << 1) | (ir >> 1)
    elif ir != IDCODE:
        if state == CAPTURE_DR:
            ir = 0                               # capture zero into BYPASS
        elif state == SHIFT_DR:
            ir = 3 * tdi
    action, bits = RELEASE, 0
    if state == CAPTURE_DR and ir == IDCODE:
        action = LOAD
    elif state == SHIFT_DR and ir == IDCODE:
        action = SHIFT
        bits = ((RESUME if dest == SHIFT_DR else RELEASE) << 1) | tdi
    elif dest == SHIFT_DR and ir == IDCODE:
        action = RESUME                           # after a pause
    elif dest in (SHIFT_IR, SHIFT_DR):
        action, bits = DRIVE, ir & 1
    # EXIT1_DR with IDCODE selected is the all-zero encoding. This lets
    # one JMP !X decide whether to drive after loading the two ID halves.
    return (bits << 11) | (action << 6) | (dest << 2) | (ir ^ IDCODE)


def _table(idcode):
    words = [_entry(a >> 4, (a >> 2 & 3) ^ IDCODE, a >> 1 & 1, a & 1) for a in range(256)]
    # RESET always selects IDCODE. Its other table entries are free.
    # Y shifts left, so load the least significant bit at the top.
    rev = 0
    for _ in range(32):
        rev = (rev << 1) | (idcode & 1)
        idcode >>= 1
    words[20], words[21] = rev >> 16, rev & 0xFFFF
    return words


def _program(tck):
    wait_low = isa.encode_wait(0, isa.WAIT_GPIO, tck)
    next_input = isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_X)
    copy_y = isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_Y)
    save_y = isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_ISR)
    return Program("jtag_target", [
        isa.encode_wait(1, isa.WAIT_GPIO, tck),    # 0. ISR already holds X
        isa.encode_in(isa.SRC_PINS, 2),            # append TMS and TDI
        isa.encode_push(),
        isa.encode_pull(),
        isa.encode_out(isa.OUT_X, 6),
        isa.encode_out(isa.OUT_PC, 5),
        isa.encode_mov(isa.MOVD_OSR, isa.MOV_OP_REVERSE, isa.SRC_Y),  # 6. RESUME
        wait_low,                                  # 7. DRIVE
        isa.encode_out(isa.OUT_PINS, 1, ds=0b11000),
        next_input,
        isa.encode_jmp(isa.JMP_ALWAYS, 0),
        wait_low,                                  # 11. RELEASE
        isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_X, ds=0b10000),
        isa.encode_jmp(isa.JMP_ALWAYS, 0),
        copy_y,                                    # 14. SHIFT, including on exit
        isa.encode_in(isa.SRC_OSR, 1),
        save_y,
        isa.encode_out(isa.OUT_NULL, 1),
        isa.encode_out(isa.OUT_PC, 4),
        isa.encode_set(isa.SET_Y, 20),             # 19. LOAD
        copy_y,
        isa.encode_push(),
        isa.encode_set(isa.SET_Y, 21),
        copy_y,
        isa.encode_push(),
        isa.encode_pull(),
        isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR),
        isa.encode_pull(),
        copy_y,
        isa.encode_in(isa.SRC_OSR, 16),
        save_y,
        isa.encode_jmp(isa.JMP_NOT_X, RELEASE),    # otherwise wraps to RESUME
    ], wrap_target=RESUME, wrap=31, sideset_size=2, sideset_opt=True, sideset_pindirs=True)


class JtagStoreTarget:
    """TMS is the pad after TDI. TDO must be bidirectional. Start with
    TCK low. Hold each level of TCK for at least 20 chip clocks (1 MHz
    at 40 MHz), changing TDI and TMS on the falling edge. The target
    samples them one tick after seeing the rising edge. A normal scan
    drives TDO only in Shift-IR or Shift-DR, after the falling edge.

    Uses one machine, both of its FIFOs, store words 0..255 and the
    look-up port. Keep the host and other store clients idle during
    scans so no look-up is delayed.
    """
    def __init__(self, host, sm, tdi, tdo, tck, idcode):
        if not 0 <= sm < host.n_sm:
            raise ValueError("no such machine")
        if (not 0 <= tdi < 15 or not 0 <= tdo < 8 or not 0 <= tck < 16
                or len({tdi, tdi + 1, tdo, tck}) != 4):
            raise ValueError("need four distinct pads with TDO on a bidirectional pad")
        if not (0 < idcode < (1 << 32) and idcode & 1):
            raise ValueError("IDCODE must be a 32-bit word with bit zero set")
        self.host, self.sm, self.tdo = host, sm, tdo
        host.set_enabled(1 << sm, False)
        host.sm_set_pindirs(sm, 0, 1 << tdo)
        host.bus.write(R.STORE_PTR, 0)
        for word in _table(idcode):
            host.bus.write(R.STORE_DATA, word)
        p = _program(tck)
        host.load_program(p, sm)
        c = SMConfig.for_program(p)
        c.set_in_pins(tdi).set_out_pins(tdo, 1).set_sideset_pins(tdo)
        c.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        host.sm_init(sm, c)
        host.sm_exec(sm, isa.encode_set(isa.SET_X, RESET << 2))
        host.sm_exec(sm, isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_X))
        host.bus.write(R.STREAM_RX, (1 << 31) | (1 << R.STREAM_LOOK_LSB) | (sm << 28))
        host.set_enabled(1 << sm)

    def stop(self):
        self.host.set_enabled(1 << self.sm, False)
        self.host.bus.write(R.STREAM_RX, 0)
        self.host.sm_set_pindirs(self.sm, 0, 1 << self.tdo)
