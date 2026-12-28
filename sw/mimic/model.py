"""Cycle-accurate reference model of the Mimic core.

One call to `Mimic.step()` is one rising edge of the system clock. The model is
written in the same shape as the hardware: every state machine first computes
its outputs from the state as it stands at the start of the cycle (`_eval`),
then all state is committed together. The RTL in src/ is verified against this
model in lockstep: after every clock the two must agree on every register.

Semantics follow the RP2040 datasheet's description of PIO. The places where
the datasheet leaves room for interpretation are listed in docs/isa.md under
"Defined behaviour".
"""

from collections import deque
from dataclasses import dataclass, field

from . import isa
from . import regs as R
from .isa import MASK32, rotl32, rotr32, bitrev32


def _bits(value, lsb, width):
    return (value >> lsb) & ((1 << width) - 1)


def _mask(n):
    return (1 << n) - 1


class FifoPair:
    """TX and RX FIFO of one state machine, sharing 2*depth entries of storage."""

    def __init__(self, depth):
        self.depth = depth
        self.tx = deque()
        self.rx = deque()
        self.join_tx = False
        self.join_rx = False

    @property
    def tx_depth(self):
        return 0 if self.join_rx else (2 * self.depth if self.join_tx else self.depth)

    @property
    def rx_depth(self):
        return 0 if self.join_tx else (2 * self.depth if self.join_rx else self.depth)

    tx_empty = property(lambda s: len(s.tx) == 0)
    tx_full = property(lambda s: len(s.tx) >= s.tx_depth)
    rx_empty = property(lambda s: len(s.rx) == 0)
    rx_full = property(lambda s: len(s.rx) >= s.rx_depth)

    def flush(self):
        self.tx.clear()
        self.rx.clear()


@dataclass
class SM:
    """State and configuration of one state machine."""
    index: int
    # architectural state
    pc: int = 0
    x: int = 0
    y: int = 0
    isr: int = 0
    osr: int = 0
    isr_cnt: int = 0
    osr_cnt: int = 32
    delay: int = 0
    exec_valid: bool = False
    exec_instr: int = 0
    forced: bool = False        # exec_instr came from the host and runs regardless of the divider
    phase: bool = False         # first half of a two-phase instruction already done
    wait_index: int = 0
    child_blocked: bool = False
    wdt_cnt: int = 0
    # clock divider
    div_cnt: int = 0
    div_frac: int = 0
    div_late: int = 0           # the carry of the tick before (MEASURED uses this one)
    sync_prev: int = 0          # the first IN pin as it was a clock ago (EDGESYNC)
    cod_rx_level: int = 0       # line coder, receiving: the level at the last bit ...
    cod_rx_run: int = 0         # ... and ones in a row
    cod_tx_level: int = 0       # sending: the same
    cod_tx_run: int = 0
    cod_tx_flip: int = 0        # Manchester: the second half of a sent bit is due at the next tick
    # Last main write, before side-set or competition with another machine.
    # (direction, SET mapping, logical value), or no claim
    held: tuple = ()
    # configuration registers
    clkdiv: int = R.CLKDIV_RESET
    execctrl: int = R.EXECCTRL_RESET
    shiftctrl: int = R.SHIFTCTRL_RESET
    pinctrl: int = R.PINCTRL_RESET
    extctrl: int = R.EXTCTRL_RESET
    wdt_limit: int = 0

    # ---- decoded configuration ------------------------------------------
    status_n = property(lambda s: _bits(s.execctrl, 0, 4))
    status_sel = property(lambda s: _bits(s.execctrl, 4, 1))
    wrap_bottom = property(lambda s: _bits(s.execctrl, 7, 5))
    wrap_top = property(lambda s: _bits(s.execctrl, 12, 5))
    sticky = property(lambda s: _bits(s.execctrl, R.EXECCTRL_OUT_STICKY_LSB, 1))
    inline_out = property(lambda s: _bits(s.execctrl, R.EXECCTRL_INLINE_OUT_EN_LSB, 1))
    enable_bit = property(lambda s: _bits(s.execctrl, R.EXECCTRL_OUT_EN_SEL_LSB, 5))
    jmp_pin = property(lambda s: _bits(s.execctrl, 24, 5))
    side_pindir = property(lambda s: _bits(s.execctrl, 29, 1))
    side_en = property(lambda s: _bits(s.execctrl, 30, 1))
    autopush = property(lambda s: _bits(s.shiftctrl, 16, 1))
    autopull = property(lambda s: _bits(s.shiftctrl, 17, 1))
    in_shiftdir = property(lambda s: _bits(s.shiftctrl, 18, 1))
    out_shiftdir = property(lambda s: _bits(s.shiftctrl, 19, 1))
    push_thresh = property(lambda s: _bits(s.shiftctrl, 20, 5) or 32)
    pull_thresh = property(lambda s: _bits(s.shiftctrl, 25, 5) or 32)
    out_base = property(lambda s: _bits(s.pinctrl, 0, 5))
    set_base = property(lambda s: _bits(s.pinctrl, 5, 5))
    sideset_base = property(lambda s: _bits(s.pinctrl, 10, 5))
    in_base = property(lambda s: _bits(s.pinctrl, 15, 5))
    out_count = property(lambda s: min(_bits(s.pinctrl, 20, 6), 32))
    set_count = property(lambda s: min(_bits(s.pinctrl, 26, 3), 5))
    sideset_count = property(lambda s: min(_bits(s.pinctrl, 29, 3), 5))
    hostw = property(lambda s: _bits(s.extctrl, 8, 2))
    txlink = property(lambda s: _bits(s.extctrl, 11, 1))
    crc_attach = property(lambda s: _bits(s.extctrl, 12, 1))
    edgesync = property(lambda s: _bits(s.extctrl, R.EXTCTRL_EDGESYNC_LSB, 1))
    coder = property(lambda s: _bits(s.extctrl, R.EXTCTRL_CODER_LSB, 1))
    statirq = property(lambda s: _bits(s.extctrl, R.EXTCTRL_STATIRQ_LSB, 1))
    statirq_flag = property(lambda s: 4 + _bits(s.extctrl, R.EXTCTRL_STATIRQ_SEL_LSB, 2))
    wdt_en = property(lambda s: _bits(s.extctrl, 16, 1))
    wdt_vec = property(lambda s: _bits(s.extctrl, 17, 5))
    wdt_log2 = property(lambda s: min(_bits(s.extctrl, 24, 5), 23))
    wdt_exact = property(lambda s: _bits(s.extctrl, R.EXTCTRL_WDT_EXACT_LSB, 1))
    div_int = property(lambda s: _bits(s.clkdiv, 16, 16))
    div_fracval = property(lambda s: _bits(s.clkdiv, 8, 8))


@dataclass
class _Effects:
    """What one state machine wants to do this cycle."""
    nxt: dict = field(default_factory=dict)   # next values of architectural state
    pins_val: int = 0
    pins_mask: int = 0
    coded: str = ""             # what the machine's line coder did (for coverage)
    status_held: bool = False   # STATUS was read as all-ones because of its IRQ flag alone (for coverage)
    cod_flip: bool = False      # the line coder sent the second half of a Manchester bit (for coverage)
    w_used: bool = False        # the instruction writes pins or directions itself (even if it stalls)
    vpin_val: int = 0           # write to the CRC unit's control pins 24..26 ...
    vpin_mask: int = 0          # ... as three bits
    dirs_val: int = 0
    dirs_mask: int = 0
    irq_set: int = 0
    irq_clr: int = 0
    push: bool = False
    push_data: int = 0
    pop: bool = False
    txstall: bool = False
    rxstall: bool = False
    wdt_fire: bool = False
    evaluated: bool = False     # an instruction was evaluated this cycle
    stalled: bool = False
    instr: int = 0
    crc_bit: int = -1           # 0 or 1: a data bit for the CRC unit; -1: none
    crc_sent: bool = False      # an OUT took its bit from the CRC unit
    mrx_take: bool = False      # a coded IN took the Manchester receiver's bit


MRX_IDLE, MRX_PRE, MRX_DATA = 0, 1, 2


def mrx_sample(state, x, clock48=False):
    """The Manchester receiver, one half-clock sample of the line.

    state: (prev, st, q, seen, alt, last). Returns the next state, what the
    sample brought: None, "start" (the start of a frame has been seen: what
    follows is its bits), ("bit", value), or "end"; and which way q was moved
    to follow the sender: "early", "late" or None.

    At 40 MHz q counts the samples of a bit; the edge in the middle of a bit belongs at
    q = 0 or 1. An edge seen there, or one sample to either side (q = 7, 2),
    is that edge, and gives the bit: the level after it. One sample to either
    side also moves q a sample towards the edge, which is how the receiver
    follows a sender whose clock is not ours. An edge anywhere else is the
    edge between two bits. A bit with no edge in its middle ends the frame.
    A frame starts with a 1 after a 1 at the end of at least six bits that
    alternate (IEEE 802.3: 62 of them, then 1 1)."""
    # In mode 1, (seen, q) counts half clocks from one midpoint to
    # the next. In mode 2, q counts in fifths of a half clock modulo
    # 48. Its three extra bits are saved separately by the core.
    tracking = clock48 == 2
    prev, st, q, seen, alt, last = state
    edge, what = x != prev, None
    if st == MRX_IDLE:
        if edge:
            st, q, seen, alt, last = MRX_PRE, 5 if tracking else 1, int(clock48 != 1), 0, x
        return (x, st, q, seen, alt, last), None, None
    age = (seen << 3) | q
    take = edge and (7 <= age <= 12 if clock48 else not seen and q in (7, 0, 1, 2))
    if tracking:
        # The beginning of the alternating preamble has no extra edges.
        # After the first six bits use a half-bit-wide window.
        radius = 18 if st == MRX_PRE and alt < 6 else 12
        in_window = q <= radius or q >= 48 - radius
        take = edge and not seen and in_window
        if not in_window:
            if not seen and q <= radius + 5:
                what, st = ("end" if st == MRX_DATA else None), MRX_IDLE
            seen = 0
    elif clock48:
        if not take and age >= 12:
            what, st = ("end" if st == MRX_DATA else None), MRX_IDLE
    elif q == 3:
        if not seen:
            what, st = ("end" if st == MRX_DATA else None), MRX_IDLE
        seen = 0
    if take:
        seen = 1
        if st == MRX_DATA:
            what = ("bit", x)
        elif x != last:
            alt = min(alt + 1, 7)
        elif x and alt >= 6:
            st, what = MRX_DATA, "start"
        else:
            st = MRX_IDLE
        last = x
    if tracking:
        # Follow slow changes of clock. One badly displaced edge moves
        # the estimated centre at most one fifth of a sample.
        adjust = 1 if 24 <= q < 44 else -1 if 4 < q < 24 else 0
        q = (q + 5 + (adjust if take else 0)) % 48
        return (x, st, q, seen, alt, last), what, None
    if clock48:
        age = 1 if take else (age + 1) & 15
        return (x, st, age & 7, age >> 3, alt, last), what, None
    moved = None if not take else "late" if q == 2 else "early" if q == 7 else None
    q = (q + (0 if moved == "late" else 2 if moved == "early" else 1)) & 7
    return (x, st, q, seen, alt, last), what, moved


class _Accumulator:
    """Two owners can shift on the same clock. Both see the same bank writes."""

    def _reset_crc(self):
        self.vpin_out = 0           # latches of the virtual output pins 24..26 (CRC controls)
        self.crc_owner = 0          # the machine that switched the CRC unit on
        self.crc_reg = 0            # CRC unit: the register,
        self.crc_was_en = 0         #   whether it was enabled in the clock before,
        self.crc_poly = [0, 0]      #   and per parameter set the polynomial,
        self.crc_res = [0, 0]       #   the residue to compare with,
        self.crc_seed = [0, 0]      #   the optional start word,
        self.crc_ctrl = 0           #   and the start value / send inversion bits

    # -------------------------------------------------------------- CRC unit
    crc_en = property(lambda s: s.vpin_out & 1)
    crc_send = property(lambda s: (s.vpin_out >> 1) & 1)
    crc_set = property(lambda s: (s.vpin_out >> 2) & 1)

    @property
    def crc_init(self):
        """Start word of the selected set, or zero or ones across the CRC's
        width. The width is where the polynomial's lowest term is: a W-bit
        polynomial is written in the top W bits, and its constant term is 1."""
        k = self.crc_set
        flags = self.crc_ctrl >> (8 * k)
        if flags & 4:
            return self.crc_seed[k]
        if not flags & 1 or not self.crc_poly[k]:
            return 0
        low = self.crc_poly[k] & -self.crc_poly[k]          # lowest set bit
        return MASK32 & ~(low - 1)

    @property
    def crc(self):
        """The CRC as the unit has it now. Until the unit has been enabled
        for a whole clock that is the start value of the set selected now,
        so one `set pins` can choose the set and enable the unit together."""
        return self.crc_reg if self.crc_en and self.crc_was_en else self.crc_init

    @property
    def crc_ok(self):
        # both virtual input pins read 0 while the unit is disabled, so a
        # program that knows nothing of it sees pins 24 and 25 low, as before
        return int(self.crc_en and self.crc == self.crc_res[self.crc_set])

    @property
    def crc_send_bit(self):
        if not self.crc_en:
            return 0
        return (self.crc >> 31) ^ ((self.crc_ctrl >> (8 * self.crc_set + 1)) & 1)

    def _clock_crc(self, effects, host, members):
        # CRC unit, on its controls as they were at the start of the clock.
        if self.crc_en:
            now = crc = self.crc
            poly = self.crc_poly[self.crc_set]
            for i, e in enumerate(effects):
                if i != self.crc_owner:
                    continue                # the unit takes bits only from the machine that switched it on
                if self.crc_send:
                    if e.crc_sent:
                        crc = (now << 1) & MASK32
                elif e.crc_bit >= 0:
                    fb = (now >> 31) ^ e.crc_bit
                    crc = ((now << 1) & MASK32) ^ (poly if fb else 0)
            self.crc_reg = crc
        self.crc_was_en = self.crc_en
        for k in (0, 1):
            self.crc_poly[k] = host.get(("crc_poly", k), self.crc_poly[k])
            self.crc_res[k] = host.get(("crc_res", k), self.crc_res[k])
            self.crc_seed[k] = host.get(("crc_seed", k), self.crc_seed[k])
        self.crc_ctrl = host.get("crc_ctrl", self.crc_ctrl)

        for i, e in enumerate(effects):
            if not (members >> i) & 1:
                continue
            was, mask = self.vpin_out, e.vpin_mask
            # a unit that is on belongs to the machine that switched it on;
            # nobody else can change its controls
            if was & 1 and self.crc_owner != i:
                mask = 0
            self.vpin_out = (was & ~mask) | (e.vpin_val & mask)
            if self.vpin_out & ~was & 1:
                self.crc_owner = i


class Mimic(_Accumulator):
    """The whole core: state machines, instruction memory, FIFOs, pins, IRQ flags."""

    def __init__(self, n_sm=4, fifo_depth=4, imem_size=32):
        self.n_sm = n_sm
        self.fifo_depth = fifo_depth
        self.imem_size = imem_size
        self.reset()

    # ------------------------------------------------------------------ reset
    def reset(self):
        self.sm = [SM(i) for i in range(self.n_sm)]
        self.fifo = [FifoPair(self.fifo_depth) for _ in range(self.n_sm)]
        # one instruction memory per machine; a host write goes to every
        # memory selected by imem_mask, two clocks after the bus write
        self.imem = [[0] * self.imem_size for _ in range(self.n_sm)]
        self.imem_ptr = 0
        self.imem_mask = (1 << self.n_sm) - 1
        # write sequencer (see regs.is_sequenced)
        self.sw_stage = 0          # 0 idle, 1 set-up, 2 writing
        self.sw_addr = self.sw_data = 0
        self.iw_addr = self.iw_mask = 0
        self.sm_enable = 0
        self.irq = 0
        self.fdebug = 0
        self.inte = 0
        self.syscfg = 0
        self.sync_bypass = 0
        self.out_inv = 0            # pad overrides: invert level, enable, input
        self.oe_inv = 0
        self.in_inv = 0
        self.pin_match = 0          # PIN_MATCH: [15:0] levels, [31:16] which pads count
        self.pin_match_b = self.match_b_q = 0
        self.match_q = 0            # pin 26: they all had their levels, a clock ago
        self.pad_out = 0            # 16 output latches
        self._reset_crc()
        self.aux = _Accumulator()
        self.aux._reset_crc()
        self.crc_route = 0
        self.edge_synced = []
        self.cod_ctrl = 0           # line coder settings (CODER_CTRL), shared by the machines' coders
        self.coded = []             # what the coders did in this clock (for coverage)
        self.status_held = 0        # machines that read STATUS as all-ones because of an IRQ flag alone (for coverage)
        self.cod_flips = 0          # second halves of Manchester bits sent in this clock (for coverage)
        self.pad_oe = 0             # 8 output enables (bidirectional pads only)
        self.sync0 = 0
        self.sync1 = 0
        self.input_stage = 0
        # Manchester receiver: the line sampled on the falling edge of the
        # clock too, the decoder's state (mrx_sample), and the bit it holds
        # for a machine's coded IN
        self.pio_compat = 0
        self.mrx_clock = self.mrx_phase_hi = 0
        self.mrx_n1 = 0
        self.mrx = (0, MRX_IDLE, 0, 0, 0, 0)
        self.mrx_valid = self.mrx_bit = 0
        self.mrx_did = []           # what the receiver did in this clock (for coverage)
        self.pads_before = 0        # the pads as they were a clock ago (model only: see step)
        self.cycle = 0
        self.last = [None] * self.n_sm   # last _Effects per machine, for tracing
        self.linked = {}                 # destination machine -> word moved by a FIFO link this clock

    # ------------------------------------------------------------ pin vector
    def _pad_inputs(self, pads_in):
        """Value at the input of the synchronisers."""
        if self.syscfg & 1:
            # internal loopback: every pad reads what the chip drives; a
            # bidirectional pad that is not driven reads 1, like a pulled-up wire
            out, oe = self.pads_out, self.pads_oe
            lo = (out & oe) | (~oe & 0xFF)
            value = (out & 0xFF00) | lo
        else:
            value = pads_in & 0xFFFF
        return value ^ self.in_inv

    @property
    def pads_out(self):
        """Levels at the 16 output pads (the latches through the invert override)."""
        return self.pad_out ^ self.out_inv

    @property
    def pads_oe(self):
        """Output enables of the 8 bidirectional pads, through the override."""
        return self.pad_oe ^ self.oe_inv

    def pin_vector(self, pads_in):
        """The 32-bit pin vector the state machines see this cycle."""
        raw = self._pad_inputs(pads_in)
        phys = (self.sync1 & ~self.sync_bypass | raw & self.sync_bypass) & 0xFFFF
        if self.pio_compat & (1 << R.PIO_COMPAT_INPUT_STAGE_LSB):
            phys = self.input_stage
        if self.pio_compat & (1 << R.PIO_COMPAT_PAD_INPUTS_LSB):
            return phys
        v = (phys | ((self.irq & 0xFF) << R.VPIN_IRQ_LSB)
             | (self.crc_ok << R.VPIN_CRC_OK) | (self.crc_send_bit << R.VPIN_CRC_BIT)
             | (self.match_q << R.VPIN_MATCH) | (self.match_b_q << R.VPIN_MATCH_B)
             | (self.aux.crc_ok << R.VPIN_AUX_OK) | (self.aux.crc_send_bit << R.VPIN_AUX_BIT))
        # pin 27: the pair is driven (not both of its lines low); with
        # Manchester, a frame is arriving
        if self.cod_pair is not None:
            on = self.mrx[1] == MRX_DATA if self.cod_manch else (phys >> self.cod_pair) & 3 != 0
            v |= int(on) << R.VPIN_LINE
        return v

    cod_nrzi = property(lambda s: (s.cod_ctrl >> R.CODER_NRZI_LSB) & 1)
    cod_stuff = property(lambda s: (s.cod_ctrl >> R.CODER_STUFF_LSB) & 7)
    cod_idle = property(lambda s: (s.cod_ctrl >> R.CODER_IDLE_LSB) & 1)
    cod_manch = property(lambda s: (s.cod_ctrl >> R.CODER_MANCH_LSB) & 1)
    cod_levels = property(lambda s: (s.cod_ctrl >> R.CODER_LEVELS_LSB) & 1)
    cod_pair = property(lambda s: (s.cod_ctrl >> R.CODER_PAIR_LSB) & 15
                        if (s.cod_ctrl >> R.CODER_PAIR_EN_LSB) & 1 else None)


    def _cod_stuff_due(self, sm, side=None):
        """The machine's next one-bit shift through its coder is a stuff bit
        (on the given side, or on either)."""
        if not (sm.coder and self.cod_stuff):
            return False
        return ((side != "tx" and sm.cod_rx_run >= self.cod_stuff)
                or (side != "rx" and sm.cod_tx_run >= self.cod_stuff))

    # -------------------------------------------------------------- one cycle
    def step(self, pads_in=0, bus=None, mid=None):
        """Advance one clock.

        pads_in: 16-bit value at the pads ({ui_in[7:0], uio_in[7:0]}) at the
                 clock edge that ends this clock.
        bus:     None, ("w", addr, data) or ("r", addr).
        mid:     the pads half a clock earlier, at the falling edge, where
                 the Manchester receiver takes a sample of its own. Left
                 out: as they were at the edge before (pads that change once
                 a clock, just after the rising edge).
        Returns the bus read data for a read, else None.
        """
        raw = self._pad_inputs(pads_in)
        sampled = (self.sync1 & ~self.sync_bypass | raw & self.sync_bypass) & 0xFFFF
        raw_mid = self._pad_inputs(self.pads_before if mid is None else mid)
        self.pads_before = pads_in
        mrx_pair = (self.cod_ctrl >> R.CODER_PAIR_LSB) & 15      # the receiver's pad, whether it is on or not
        mrx_on = self.cod_pair is not None and self.cod_manch
        pins = self.pin_vector(pads_in)
        # what JMP PIN and WAIT GPIO see: INPUT_STAGE's extra clock is only on
        # the way through IN_BASE (measured: verif/silicon/pio_input_age.py)
        self.pins_now = pins & ~0xFFFF | sampled
        # pin 26 of the next clock: the pads as the machines see them in this one
        # (through the synchronisers and PAD_IN_INV), against PIN_MATCH as it is now
        def matches(config):
            mask = config >> R.PIN_MATCH_MASK_LSB
            return int(mask != 0 and (pins ^ config) & mask == 0)

        match_next = matches(self.pin_match)
        match_b_next = matches(self.pin_match_b)
        oe_start = self.pads_oe             # which pads the chip is driving, as this clock begins
        cod_idle, cod_levels = self.cod_idle, self.cod_levels
        irq_now = self.irq

        # 1. every state machine evaluates against start-of-cycle state
        effects = []
        for sm in self.sm:
            f = self.fifo[sm.index]
            tick = sm.div_cnt == 0
            enabled = bool((self.sm_enable >> sm.index) & 1)
            e = self._eval(sm, f, pins, irq_now, tick, enabled)
            # A retained write is an input to this clock's arbitration, even
            # on divider gaps, stalls and stopped machines. Side-set still wins.
            if sm.sticky and sm.held and "held" not in e.nxt:
                dirs, use_set, data = sm.held
                base, count = (sm.set_base, sm.set_count) if use_set else (sm.out_base, sm.out_count)
                mask = rotl32(_mask(count), base)
                value = rotl32(data, base)
                if dirs:
                    e.dirs_val |= value & mask & ~e.dirs_mask
                    e.dirs_mask |= mask
                else:
                    e.pins_val |= value & mask & ~e.pins_mask
                    e.pins_mask |= mask
            effects.append(e)
        self.last = effects

        # 2. host bus access, also against start-of-cycle state
        rdata = None
        host = {}
        if bus is not None:
            if bus[0] == "r":
                rdata = self._bus_read(bus[1], host, pins)
            elif not R.is_sequenced(bus[1], self.n_sm):
                self._bus_write(bus[1], bus[2] & MASK32, host)
        # a sequenced write lands the clock after its set-up clock ...
        if self.sw_stage == 1:
            self._bus_write(self.sw_addr, self.sw_data, host)
        # ... and a new one is taken unless one is in those two clocks
        sw_accept = bus is not None and bus[0] == "w" and R.is_sequenced(bus[1], self.n_sm) \
            and self.sw_stage == 0

        # 3. commit ------------------------------------------------------
        # Never move an active owner, even on the clock it takes control.
        route = self.crc_route
        if ("crc_route" in host and not self.crc_en and not self.aux.crc_en
                and not any(e.vpin_mask & 1 for e in effects)):
            self.crc_route = host["crc_route"]
        self._clock_crc(effects, host, ~route)
        self.aux._clock_crc(effects, host, route)
        self.cod_ctrl = host.get("cod_ctrl", self.cod_ctrl)

        # pads: higher-numbered state machines win
        # line coder (model only): follows the attached machine's one-bit shifts
        self.coded = [e.coded for e in effects]
        self.status_held = sum(e.status_held for e in effects)
        self.cod_flips = sum(e.cod_flip for e in effects)
        for i, e in enumerate(effects):
            self.pad_out = ((self.pad_out & ~e.pins_mask) | (e.pins_val & e.pins_mask)) & 0xFFFF
            self.pad_oe = ((self.pad_oe & ~e.dirs_mask) | (e.dirs_val & e.dirs_mask)) & 0xFF

        # IRQ flags: a set wins over a clear in the same cycle
        irq_set = host.get("irq_force", 0)
        irq_clr = host.get("irq_clear", 0)
        for e in effects:
            irq_set |= e.irq_set
            irq_clr |= e.irq_clr
        self.irq = ((self.irq & ~irq_clr) | irq_set) & 0xFF

        # sticky debug flags (a set wins over a host clear)
        self.fdebug &= ~host.get("fdebug_clear", 0)
        self.fdebug |= host.get("fdebug_set", 0)
        for i, e in enumerate(effects):
            if e.txstall:
                self.fdebug |= 1 << (R.FDEBUG_TXSTALL_LSB + i)
            if e.rxstall:
                self.fdebug |= 1 << (R.FDEBUG_RXSTALL_LSB + i)
            if e.wdt_fire:
                self.fdebug |= 1 << (R.FDEBUG_WDT_LSB + i)

        # FIFO links: a linked TX FIFO takes the word at the head of the RX
        # FIFO of the machine before it, when there is one and there is room,
        # unless the host is at either FIFO this clock or either is flushed.
        # Decided, like everything else, on the state at the start of the clock.
        def flushing(i):
            w = host.get(("shiftctrl", i))
            f = self.fifo[i]
            return w is not None and (bool(w >> 30 & 1), bool(w >> 31 & 1)) != (f.join_tx, f.join_rx)
        links = {}
        for i, sm in enumerate(self.sm):
            if i == 0:
                continue                 # a chain: machine 0 has no machine before it
            p = i - 1
            if (sm.txlink and not self.fifo[p].rx_empty and not self.fifo[i].tx_full
                    and host.get("txf_wr") != i and host.get("rxf_rd") != p
                    and not flushing(i) and not flushing(p)):
                links[i] = self.fifo[p].rx[0]
        self.linked = links

        # FIFOs
        for i, e in enumerate(effects):
            f = self.fifo[i]
            if e.pop:
                f.tx.popleft()
            if host.get("rx_pop") == i or i + 1 in links:
                f.rx.popleft()
            if e.push:
                f.rx.append(e.push_data)
            if host.get("tx_push", (None,))[0] == i:
                f.tx.append(host["tx_push"][1])
            if i in links:
                f.tx.append(links[i])

        # state machine registers
        restart = host.get("sm_restart", 0)
        div_restart = host.get("clkdiv_restart", 0)
        self.edge_synced = []       # machines whose divider followed an edge in this clock (for coverage)
        for i, (sm, e) in enumerate(zip(self.sm, effects)):
            for k, v in e.nxt.items():
                setattr(sm, k, v)
            # the machine's line coder starts afresh, whatever it did in this
            # clock: on the receiving side while both of its lines are low, on
            # the sending side while the chip is not driving its first OUT pin
            if rotr32(pins, sm.in_base) & 3 == 0 and not cod_levels:
                sm.cod_rx_level, sm.cod_rx_run = cod_idle, 0
            if sm.out_base < 8 and not (oe_start >> sm.out_base) & 1:
                sm.cod_tx_level, sm.cod_tx_run, sm.cod_tx_flip = cod_idle, 0, 0
            # clock divider: free running
            if sm.div_cnt == 0:
                total = sm.div_frac + sm.div_fracval
                sm.div_frac = total & 0xFF
                carry, sm.div_late = sm.div_late if self.measured else total >> 8, total >> 8
                if self.measured and sm.div_int == 0:
                    carry = 0           # the counter has no room for a period of 65,537
                sm.div_cnt = (sm.div_int - 1 + carry) & 0xFFFF
            else:
                sm.div_cnt -= 1
            # EDGESYNC: a change of the machine's first IN pin puts the divider
            # half a period before its next tick, so the ticks follow the line
            in0 = (pins >> sm.in_base) & 1
            driven = sm.in_base < 8 and (oe_start >> sm.in_base) & 1        # not on the chip's own edges
            if sm.edgesync and in0 != sm.sync_prev and not driven:
                sm.div_cnt = ((sm.div_int - 1) & 0xFFFF) >> 1
                sm.div_frac = sm.div_late = 0
                self.edge_synced.append(i)
            sm.sync_prev = in0
            if (div_restart >> i) & 1:
                sm.div_cnt = 0
                sm.div_frac = sm.div_late = 0
            if (restart >> i) & 1:
                sm.cod_rx_level = sm.cod_tx_level = cod_idle
                sm.cod_rx_run = sm.cod_tx_run = sm.cod_tx_flip = 0
                sm.isr = 0
                sm.isr_cnt = 0
                sm.osr_cnt = 32
                sm.delay = 0
                sm.phase = False
                sm.exec_valid = False
                sm.forced = False
                sm.child_blocked = False
                sm.wdt_cnt = 0
            forced = host.get("force_instr")
            if forced is not None and forced[0] == i:
                sm.exec_instr = forced[1]
                sm.exec_valid = True
                sm.forced = True
                sm.child_blocked = False
                if not self.measured:
                    sm.phase = False
                    sm.delay = 0
                sm.wdt_cnt = 0
            for name in ("clkdiv", "execctrl", "pinctrl", "extctrl", "wdt_limit"):
                w = host.get((name, i))
                if w is not None:
                    setattr(sm, name, w)
            if "pio_compat" in host and not host["pio_compat"] & 1:
                sm.execctrl &= ~R.EXECCTRL_OUT_WMASK
            if (restart >> i) & 1 or not sm.sticky:
                sm.held = ()
            w = host.get(("shiftctrl", i))
            if w is not None:
                f = self.fifo[i]
                jt, jr = bool(w >> 30 & 1), bool(w >> 31 & 1)
                if (jt, jr) != (f.join_tx, f.join_rx):
                    f.flush()
                f.join_tx, f.join_rx = jt, jr
                sm.shiftctrl = w

        # global registers
        if "pio_compat" in host:
            self.pio_compat = host["pio_compat"]
        if "sm_enable" in host:
            self.sm_enable = host["sm_enable"]
        if "inte" in host:
            self.inte = host["inte"]
        if "syscfg" in host:
            self.syscfg = host["syscfg"]
        for name in ("out_inv", "oe_inv", "in_inv", "pin_match", "pin_match_b"):
            if name in host:
                setattr(self, name, host[name])
        self.match_q = match_next
        self.match_b_q = match_b_next
        if "sync_bypass" in host:
            self.sync_bypass = host["sync_bypass"]
        # instruction-memory write sequencer: the word and its address are
        # held still for a clock before and after the clock in which the
        # memory takes them, so the memory can be built from latches. A write
        # arriving in the two clocks after another is refused here. (Two
        # writes of the host's never meet: the SPI interface cannot produce
        # them. One that meets a page word of the store's engine is made
        # again by the store, sw/mimic/store.py.)
        if "imem_write" in host:
            for i in range(self.n_sm):
                if self.iw_mask >> i & 1:
                    self.imem[i][self.iw_addr] = host["imem_write"]
        self.sw_stage = (0, 2, 0)[self.sw_stage]
        if sw_accept:
            self.sw_addr, self.sw_data, self.sw_stage = bus[1], bus[2] & MASK32, 1
            if bus[1] == R.IMEM_DATA:
                self.iw_addr, self.iw_mask = self.imem_ptr, self.imem_mask
                self.imem_ptr = (self.imem_ptr + 1) % self.imem_size
        if "imem_ptr" in host:
            self.imem_ptr, self.imem_mask = host["imem_ptr"]

        # Manchester receiver: two samples of its pad a clock, the one the
        # synchroniser holds and the one taken half a clock after it
        st, did = self.mrx, []
        if self.mrx_clock == 2:
            st = st[:2] + (st[2] | self.mrx_phase_hi << 3,) + st[3:]
        got = None
        for x in ((self.sync1 >> mrx_pair) & 1, self.mrx_n1):
            st, what, moved = mrx_sample(st, x, self.mrx_clock)
            did.append(moved)
            if what:
                did.append(what if isinstance(what, str) else "bit")
                got = what
        if any(e.mrx_take for e in effects) or got == "start":
            self.mrx_valid = 0
        if isinstance(got, tuple):
            did.append("bit lost" if self.mrx_valid else "")
            self.mrx_valid, self.mrx_bit = 1, got[1]
        if not mrx_on:
            st, self.mrx_valid = (st[0], MRX_IDLE) + st[2:], 0
        self.mrx_phase_hi = st[2] >> 3
        self.mrx = st[:2] + (st[2] & 7,) + st[3:]
        self.mrx_did = [d for d in did if d]
        self.mrx_n1 = (raw_mid >> mrx_pair) & 1
        if "mrx_clock" in host and not mrx_on:
            self.mrx_clock = host["mrx_clock"]

        # input synchronisers
        self.input_stage = sampled
        self.sync1 = self.sync0
        self.sync0 = raw
        self.cycle += 1
        return rdata

    # ------------------------------------------------- state machine: 1 cycle
    @property
    def measured(self):
        return bool(self.pio_compat & (1 << R.PIO_COMPAT_MEASURED_LSB))

    @property
    def v0(self):
        return bool(self.pio_compat & (1 << R.PIO_COMPAT_V0_LSB))

    def _eval(self, sm, fifo, pins, irq, tick, enabled):
        e = _Effects()
        active = sm.forced or (enabled and tick)
        if not active:
            # The flag is looked at on every clock, between ticks and on a
            # stopped machine too (measured 2026-12-25, pio_irq_release.py).
            # The wait is over then, and so is the watchdog's count of it.
            if self.measured and sm.phase and not irq & (1 << sm.wait_index):
                e.nxt.update(phase=False, wdt_cnt=0)
            return e

        osr, osr_cnt = sm.osr, sm.osr_cnt
        osr_written = False

        if self.measured and sm.phase and not sm.forced:
            # IRQ WAIT has retired. Poll the resolved flag without
            # executing the following word, even on the release tick.
            e.stalled = True
            waiting = bool(irq & (1 << sm.wait_index))
            due = sm.wdt_cnt >= sm.wdt_limit if sm.wdt_exact else (sm.wdt_cnt >> sm.wdt_log2) & 1
            if waiting and self.cod_levels:
                e.nxt.update(cod_rx_level=self.cod_idle, cod_rx_run=0)
            if waiting and sm.wdt_en and due:
                e.wdt_fire = True
                e.nxt.update(pc=sm.wdt_vec, phase=False, exec_valid=False,
                             forced=False, wdt_cnt=0)
            else:
                e.nxt.update(phase=waiting, wdt_cnt=min(sm.wdt_cnt + 1, 0xFFFFFF) if waiting else 0)
        elif not sm.forced and sm.delay > 0:
            e.nxt["delay"] = sm.delay - 1
        else:
            instr = sm.exec_instr if sm.exec_valid else \
                self.imem[sm.index][sm.pc]
            e.evaluated = True
            e.instr = instr
            r = self._execute(sm, fifo, pins, irq, instr, e)
            e.nxt["child_blocked"] = sm.exec_valid and e.stalled and not e.wdt_fire
            osr, osr_cnt, osr_written = r

        # line coder, Manchester: one tick after a coded OUT the pair is
        # inverted, whatever the machine does in that tick (a delay, a stall,
        # another instruction), through the instruction's pin-write path: so
        # not if that instruction writes pins or directions itself, where the
        # second half is dropped. Side-set on the same pins wins, as always.
        if sm.cod_tx_flip and enabled and tick and "cod_tx_flip" not in e.nxt:
            e.nxt["cod_tx_flip"] = 0
            if not e.w_used:
                level = sm.cod_tx_level ^ 1
                pair = rotl32(level | ((level ^ 1) << 1), sm.out_base)
                m = rotl32(3, sm.out_base) & ~e.pins_mask
                e.pins_val = (e.pins_val & ~m) | (pair & m)
                e.pins_mask |= m
                e.nxt["cod_tx_level"] = level
                e.cod_flip = True
                if sm.sticky:
                    e.nxt["held"] = ()  # the automatic half is a single strobe

        # background autopull (datasheet 3.5.4.2): whenever the OSR is empty at
        # the end of an active cycle and the instruction did not load it itself
        # On a Pico an OUT gets its next word in its own tick only if it ends
        # exactly on the threshold. If it goes past, the word comes a tick
        # later (measured 2026-12-26, pio_refill.py). The count stops at 32.
        out_past = self.measured and e.evaluated and e.instr >> 13 == isa.OP_OUT \
            and sm.osr_cnt < sm.pull_thresh != osr_cnt
        if sm.autopull and not osr_written and osr_cnt >= sm.pull_thresh \
                and not out_past and not fifo.tx_empty and not e.pop:
            osr = fifo.tx[0]
            osr_cnt = 0
            e.pop = True
        if osr != sm.osr:
            e.nxt["osr"] = osr
        if osr_cnt != sm.osr_cnt:
            e.nxt["osr_cnt"] = osr_cnt
        return e

    def _execute(self, sm, fifo, pins, irq, instr, e):
        """Evaluate one instruction. Fills `e`; returns (osr, osr_cnt, osr_written)."""
        op = instr >> 13
        ds = (instr >> 8) & 0x1F
        arg = instr & 0xFF
        idx = arg & 0x1F
        hi = arg >> 5
        nxt = e.nxt

        x, y, isr, osr = sm.x, sm.y, sm.isr, sm.osr
        isr_cnt, osr_cnt = sm.isr_cnt, sm.osr_cnt
        osr_written = False
        stall = False
        phase_next = self.measured and sm.forced and sm.phase
        wait_stall = False      # stalled on WAIT or IRQ wait: counts for the watchdog
        jump = None
        exec_new = None
        w_pins = w_dirs = None  # (data, base, count)

        in_pins = rotr32(pins, sm.in_base)

        if op == isa.OP_JMP:
            if hi == isa.JMP_ALWAYS:
                take = True
            elif hi == isa.JMP_NOT_X:
                take = x == 0
            elif hi in (isa.JMP_X_DEC, isa.JMP_Y_DEC) and self._cod_stuff_due(sm):
                take = True                 # a stuff bit is due: it takes one turn of the loop, uncounted
                e.coded = "jmp held"
            elif hi == isa.JMP_X_DEC:
                take = x != 0
                x = (x - 1) & MASK32
            elif hi == isa.JMP_NOT_Y:
                take = y == 0
            elif hi == isa.JMP_Y_DEC:
                take = y != 0
                y = (y - 1) & MASK32
            elif hi == isa.JMP_X_NE_Y:
                take = x != y
            elif hi == isa.JMP_PIN:
                take = bool((self.pins_now >> sm.jmp_pin) & 1)
            else:
                take = osr_cnt < sm.pull_thresh
            if take:
                jump = idx

        elif op == isa.OP_WAIT:
            pol = arg >> 7
            src = (arg >> 5) & 3
            if src == isa.WAIT_IRQ:
                n = isa.irq_index(idx, sm.index)
                level = (irq >> n) & 1
                if level == pol and pol:
                    e.irq_clr |= 1 << n
            else:
                if src == isa.WAIT_GPIO:
                    n = idx
                elif src == isa.WAIT_PIN:
                    n = (idx + sm.in_base) & 31
                else:
                    n = (sm.jmp_pin + (idx & 3)) & 31
                level = ((pins if src == isa.WAIT_PIN else self.pins_now) >> n) & 1
            stall = wait_stall = level != pol and not (self.v0 and src == 3)

        elif op == isa.OP_IN:
            n = idx or 32
            src = (in_pins, x, y, 0, 0, self._status(sm, fifo, irq, e, hi == 5), isr, osr)[hi]
            data = src & _mask(n)
            coded = sm.coder and n == 1 and hi == isa.SRC_PINS
            dropped = False
            mrx = bool(self.cod_manch and sm.index == 0)     # only machine 0 is wired to the Manchester receiver
            if coded and mrx and not self.mrx_valid:
                # Manchester: the bit is the receiver's, and it has none.
                # A wait like any other, so the watchdog ends it: that
                # is how a program finds the end of a frame
                stall = wait_stall = dropped = True
                e.coded = "rx wait"
                coded = False
            if coded:
                # line coder: the bit is whether the line stayed as it was;
                # a stuff bit is not shifted, not counted and not CRC'd
                level, end = in_pins & 1, int(in_pins & 3 == 0 and not self.cod_levels and not mrx)
                same = int(level == sm.cod_rx_level)
                data = self.mrx_bit if mrx else same if self.cod_nrzi else level
                e.mrx_take = mrx
                # LEVELS: the run is of equal levels, whichever they are,
                # and what is shifted in is the level
                counted = same if self.cod_nrzi or self.cod_levels else level
                # ... and neither is a bit time in which both lines are low
                dropped = self._cod_stuff_due(sm, "rx") or bool(end)
                nxt["cod_rx_level"] = level
                nxt["cod_rx_run"] = min(7, sm.cod_rx_run + 1) if counted and not dropped else 0
                e.coded = "rx stuff" if dropped and not end else "rx end" if dropped else "rx bit"
                if self.cod_levels and not self.cod_nrzi and dropped:
                    e.coded = "rx stuff of a level"
                if mrx:
                    e.coded = "rx manchester"
            if dropped:
                n = 0
            elif sm.crc_attach and n == 1:
                e.crc_bit = data
            if dropped:
                pass
            elif sm.in_shiftdir:
                isr = ((isr >> n) | (data << (32 - n))) & MASK32
            else:
                isr = ((isr << n) | data) & MASK32
            isr_cnt = min(32, isr_cnt + n)
            if not dropped and sm.autopush and isr_cnt >= sm.push_thresh:
                if fifo.rx_full:
                    # No room for the word this IN completes: the IN
                    # takes nothing and is run again on the next tick,
                    # from the same state. So the word that is pushed in
                    # the end holds the source as it is THEN (measured
                    # on an RP2040: verif/silicon/pio_in_stall.py).
                    stall = True
                    e.rxstall = True
                    isr, isr_cnt = sm.isr, sm.isr_cnt
                    nxt.pop("cod_rx_level", None)
                    nxt.pop("cod_rx_run", None)
                    e.crc_bit, e.mrx_take, e.coded = -1, False, ""
                else:
                    e.push, e.push_data = True, isr
                    isr, isr_cnt = 0, 0

        elif op == isa.OP_OUT:
            n = idx or 32
            unit = self.aux if (self.crc_route >> sm.index) & 1 else self
            crc_send = bool(sm.crc_attach and n == 1 and unit.crc_en and unit.crc_send
                            and unit.crc_owner == sm.index)
            coded = bool(sm.coder and n == 1 and hi == isa.OUT_PINS)
            stuffed = coded and self._cod_stuff_due(sm, "tx")
            if not crc_send and not stuffed and sm.autopull and osr_cnt >= sm.pull_thresh:
                stall = True
                e.txstall = fifo.tx_empty
            else:
                if stuffed:
                    data = 0                # the stuff bit: nothing else happens
                elif crc_send:
                    # the bit comes from the CRC unit; the OSR, its count and
                    # the TX FIFO are not involved
                    data = unit.crc_send_bit
                    e.crc_sent = True
                else:
                    if sm.out_shiftdir:
                        data = osr & _mask(n)
                        osr = osr >> n
                    else:
                        data = (osr >> (32 - n)) & _mask(n)
                        osr = (osr << n) & MASK32
                    osr_cnt = min(32, osr_cnt + n)
                    if sm.crc_attach and n == 1:
                        e.crc_bit = data
                if coded:
                    # line coder: a pin pair, opposite, that changes for a 0.
                    # LEVELS: the bit that is coded and counted is "the same
                    # level as the bit before", so the level sent is the data
                    # itself and a stuff bit is the opposite of the last level
                    if self.cod_levels:
                        data = 0 if stuffed else int(data == sm.cod_tx_level)
                    if self.cod_manch:
                        # the first half of the bit: low for a 1 (IEEE 802.3);
                        # the second half follows by itself at the next tick
                        level = data ^ 1
                        nxt["cod_tx_flip"] = 1
                    else:
                        level = (sm.cod_tx_level ^ (data ^ 1)) if self.cod_nrzi or self.cod_levels else data
                        # a second half still due from the time Manchester was on is
                        # due no longer (the Verilog: the flag takes the mode's value)
                        if sm.cod_tx_flip:
                            nxt["cod_tx_flip"] = 0
                    nxt["cod_tx_level"] = level
                    nxt["cod_tx_run"] = min(7, sm.cod_tx_run + 1) if data and not stuffed else 0
                    e.coded = "tx stuff" if stuffed else "tx bit"
                    if self.cod_levels and not self.cod_manch and stuffed:
                        e.coded = "tx stuff of a level"
                    data = level | ((level ^ 1) << 1)
                if hi == isa.OUT_PINS:
                    w_pins = (data, sm.out_base, sm.out_count)
                elif hi == isa.OUT_X:
                    x = data
                elif hi == isa.OUT_Y:
                    y = data
                elif hi == isa.OUT_PINDIRS:
                    w_dirs = (data, sm.out_base, sm.out_count)
                elif hi == isa.OUT_PC:
                    jump = data & 0x1F
                elif hi == isa.OUT_ISR:
                    isr, isr_cnt = data, n
                elif hi == isa.OUT_EXEC:
                    exec_new = data & 0xFFFF

        elif op == isa.OP_PUSHPULL:
            peek = arg == isa.PULL_PEEK and _bits(sm.extctrl, R.EXTCTRL_TX_PEEK_LSB, 1)
            if idx and not peek and (not self.measured or _bits(sm.extctrl, R.EXTCTRL_TX_PEEK_LSB, 1)):
                pass                                   # reserved encoding: no-op
            elif arg & 0x80:                           # PULL
                ifempty, block = arg & 0x40, arg & 0x20
                if (ifempty and osr_cnt < sm.pull_thresh) or (sm.autopull and osr_cnt == 0 and not peek):
                    pass                               # not empty / autopull barrier
                elif fifo.tx_empty:
                    e.txstall = True
                    if block:
                        stall = True
                    else:
                        osr, osr_cnt, osr_written = x, 0, True
                else:
                    osr, osr_cnt, osr_written = fifo.tx[0], 0, True
                    e.pop = not peek
            else:                                      # PUSH
                iffull, block = arg & 0x40, arg & 0x20
                if iffull and isr_cnt < sm.push_thresh:
                    pass
                elif fifo.rx_full:
                    e.rxstall = True
                    if block:
                        stall = True
                    else:
                        isr, isr_cnt = 0, 0
                else:
                    e.push, e.push_data = True, isr
                    isr, isr_cnt = 0, 0

        elif op == isa.OP_MOV:
            mop = (arg >> 3) & 3
            val = (in_pins, x, y, 0, 0, self._status(sm, fifo, irq, e, arg & 7 == 5), isr, osr)[arg & 7]
            if mop == 3 and self.pio_compat & (1 << R.PIO_COMPAT_MOV_LSB):
                val = bitrev32(val) ^ MASK32
            elif mop == isa.MOV_OP_INVERT:
                val = ~val & MASK32
            elif mop == isa.MOV_OP_REVERSE:
                val = bitrev32(val)
            if hi == isa.MOVD_PINS:
                w_pins = (val, sm.out_base, sm.out_count)
            elif hi == isa.MOVD_X:
                x = val
            elif hi == isa.MOVD_Y:
                y = val
            elif hi == isa.MOVD_PINDIRS:
                if not self.v0:
                    w_dirs = (val, sm.out_base, sm.out_count)
            elif hi == isa.MOVD_EXEC:
                exec_new = val & 0xFFFF
            elif hi == isa.MOVD_PC:
                jump = val & 0x1F
            elif hi == isa.MOVD_ISR:
                isr, isr_cnt = val, 0
            else:
                osr, osr_cnt, osr_written = val, 0, True

        elif op == isa.OP_IRQ:
            if arg & 0x80:
                pass                                   # reserved encoding: no-op
            else:
                n = isa.irq_index(idx, sm.index)
                if arg & 0x40:
                    e.irq_clr |= 1 << n
                elif sm.phase and not self.measured:
                    # flag already raised by us; wait for someone to clear it
                    if (irq >> n) & 1:
                        stall = phase_next = wait_stall = True
                else:
                    e.irq_set |= 1 << n
                    if arg & 0x20:
                        phase_next = True
                        if self.measured:
                            nxt["wait_index"] = n
                        else:
                            stall = wait_stall = True

        else:                                          # SET
            if hi == isa.SET_PINS:
                w_pins = (idx, sm.set_base, sm.set_count)
            elif hi == isa.SET_X:
                x = idx
            elif hi == isa.SET_Y:
                y = idx
            elif hi == isa.SET_PINDIRS:
                w_dirs = (idx, sm.set_base, sm.set_count)

        # ---- pin writes of the instruction, then side-set on top -----------
        e.w_used = w_pins is not None or w_dirs is not None
        if e.w_used and not stall:
            data, base, count = w_pins or w_dirs
            qualified = op == isa.OP_OUT or (self.measured and op == isa.OP_MOV and hi == isa.MOVD_PINS)
            allow = not qualified or not sm.inline_out or (data >> sm.enable_bit) & 1
            mask = rotl32(_mask(count), base) if allow else 0
            value = rotl32(data, base) & mask
            if w_dirs:
                e.dirs_mask, e.dirs_val = mask, value
            else:
                e.pins_mask, e.pins_val = mask, value
            if not allow and "cod_tx_flip" in nxt:
                nxt["cod_tx_flip"] = 0
            if sm.sticky:
                # A transparent word releases the *whole* previous write.
                nxt["held"] = (bool(w_dirs), op == isa.OP_SET, data) if allow else ()

        # The CRC unit's control pins, 24 to 26, are not part of the general
        # pin write: only SET PINS and side-set reach them, only from a
        # machine attached to the unit, and only when the base is one of those
        # three pins. To every other write, pins 24 and up are not there.
        def crc_pins(data, base, count):
            k = base - R.VPIN_CRC_LSB
            if not (sm.crc_attach and 0 <= k < R.VPIN_CRC_COUNT):
                return 0, 0
            return (_mask(count) << k) & 7, ((data & _mask(count)) << k) & 7

        if op == isa.OP_SET and hi == isa.SET_PINS and not stall:
            e.vpin_mask, e.vpin_val = crc_pins(idx, sm.set_base, sm.set_count)

        ss_count = sm.sideset_count
        delay_bits = 5 - ss_count
        delay = ds & _mask(delay_bits)
        if ss_count:
            field_ = ds >> delay_bits
            data_bits = ss_count - 1 if sm.side_en else ss_count
            if (not sm.side_en) or (ds & 0x10):
                m = rotl32(_mask(data_bits), sm.sideset_base)
                v = rotl32(field_ & _mask(data_bits), sm.sideset_base)
                if sm.side_pindir:
                    e.dirs_val = (e.dirs_val & ~m) | v
                    e.dirs_mask |= m
                else:
                    e.pins_val = (e.pins_val & ~m) | v
                    e.pins_mask |= m
                    cm, cv = crc_pins(field_, sm.sideset_base, data_bits)
                    e.vpin_val = (e.vpin_val & ~cm) | cv
                    e.vpin_mask |= cm

        # ---- commit of architectural state -----------------------------------
        e.stalled = stall
        if x != sm.x:
            nxt["x"] = x
        if y != sm.y:
            nxt["y"] = y
        if isr != sm.isr:
            nxt["isr"] = isr
        if isr_cnt != sm.isr_cnt:
            nxt["isr_cnt"] = isr_cnt

        if stall:
            if wait_stall and self.cod_levels:
                # stuffing on levels: the receiving side of the coder starts
                # afresh while the machine waits (for the line, or for a flag)
                nxt["cod_rx_level"], nxt["cod_rx_run"] = self.cod_idle, 0
            due = sm.wdt_cnt >= sm.wdt_limit if sm.wdt_exact else (sm.wdt_cnt >> sm.wdt_log2) & 1
            if wait_stall and sm.wdt_en and due:
                # stall watchdog: abandon the instruction and take the vector
                e.wdt_fire = True
                nxt.update(pc=sm.wdt_vec, phase=False, exec_valid=False,
                           forced=False, wdt_cnt=0)
            else:
                nxt["phase"] = phase_next
                if wait_stall:
                    nxt["wdt_cnt"] = min(sm.wdt_cnt + 1, 0xFFFFFF)
                else:
                    nxt["wdt_cnt"] = 0
        else:
            nxt["phase"] = phase_next
            nxt["wdt_cnt"] = 0
            was_exec = sm.exec_valid
            if exec_new is not None:
                nxt["exec_valid"] = True
                nxt["exec_instr"] = exec_new
            else:
                nxt["exec_valid"] = False
            nxt["forced"] = self.measured and sm.forced and exec_new is not None
            # the delay of an instruction that EXECs another is ignored, says
            # the datasheet. An RP2040 spends it before the child (MEASURED;
            # verif/silicon/machines.md). The child's own delay applies. Host forcing has a
            # separate opt-in rule (RP2040 datasheet, section 3.5.7).
            skip = sm.forced and self.pio_compat & (1 << R.PIO_COMPAT_IGNORE_DELAY_LSB)
            if not (self.measured and sm.forced):
                nxt["delay"] = 0 if (exec_new is not None and not self.measured) or skip else delay
            if jump is not None:
                nxt["pc"] = jump
            elif not was_exec:
                nxt["pc"] = sm.wrap_bottom if sm.pc == sm.wrap_top else (sm.pc + 1) & 0x1F
        return osr, osr_cnt, osr_written

    @staticmethod
    def _status(sm, fifo, irq, e, used):
        level = len(fifo.rx) if sm.status_sel else len(fifo.tx)
        held = sm.statirq and (irq >> sm.statirq_flag) & 1      # the flags as this clock began
        if used and held and level >= sm.status_n:
            e.status_held = True
        return MASK32 if level < sm.status_n or held else 0

    # ----------------------------------------------------------------- host bus
    def _sm_of(self, addr):
        if addr < R.SM_BASE:
            return None, None
        i, off = divmod(addr - R.SM_BASE, R.SM_STRIDE)
        if i >= self.n_sm:
            return None, None
        return i, off

    def intr(self):
        v = 0
        for i, f in enumerate(self.fifo):
            v |= (not f.rx_empty) << i
            v |= (not f.tx_full) << (4 + i)
        v |= (self.irq & 0xF) << 8
        v |= ((self.fdebug >> R.FDEBUG_WDT_LSB) & 0xF) << 12
        return v

    def host_irq(self):
        """Level of the host interrupt output."""
        return bool(self.intr() & self.inte)

    def _bus_read(self, addr, host, pins):
        i, off = self._sm_of(addr)
        if i is not None:
            sm, f = self.sm[i], self.fifo[i]
            if off == R.SM_CLKDIV:
                return sm.clkdiv
            if off == R.SM_EXECCTRL:
                return sm.execctrl | (int(sm.forced or (self.measured and sm.child_blocked)) << 31)
            if off == R.SM_SHIFTCTRL:
                return sm.shiftctrl
            if off == R.SM_ADDR:
                return sm.pc
            if off == R.SM_INSTR:
                return sm.exec_instr if sm.exec_valid and not self.measured else \
                    self.imem[sm.index][sm.pc]
            if off == R.SM_PINCTRL:
                return sm.pinctrl
            if off == R.SM_RXF:
                host["rxf_rd"] = i
                if f.rx_empty:
                    host["fdebug_set"] = 1 << (R.FDEBUG_RXUNDER_LSB + i)
                    return 0
                host["rx_pop"] = i
                return f.rx[0]
            if off == R.SM_EXTCTRL:
                return sm.extctrl
            if off == R.SM_DBG_X:
                return sm.x
            if off == R.SM_DBG_Y:
                return sm.y
            if off == R.SM_DBG_ISR:
                return sm.isr
            if off == R.SM_DBG_OSR:
                return sm.osr
            if off == R.SM_DBG_STATE:
                return (sm.isr_cnt | (sm.osr_cnt << 8) | (sm.delay << 16)
                        | (int(sm.exec_valid) << 25) | (int(sm.phase) << 26)
                        | (int(sm.forced) << 27))
            return 0
        if addr == R.CTRL:
            return self.sm_enable
        if addr == R.FSTAT:
            v = 0
            for k, f in enumerate(self.fifo):
                v |= f.rx_full << (R.FSTAT_RXFULL_LSB + k)
                v |= f.rx_empty << (R.FSTAT_RXEMPTY_LSB + k)
                v |= f.tx_full << (R.FSTAT_TXFULL_LSB + k)
                v |= f.tx_empty << (R.FSTAT_TXEMPTY_LSB + k)
            return v
        if addr == R.FDEBUG:
            return self.fdebug
        if addr == R.FLEVEL:
            v = 0
            for k, f in enumerate(self.fifo):
                v |= min(len(f.tx), 15) << (8 * k)
                v |= min(len(f.rx), 15) << (8 * k + 4)
            return v
        if addr == R.IRQ:
            return self.irq
        if addr == R.INPUT_SYNC_BYPASS:
            return self.sync_bypass
        if addr == R.DBG_PADOUT:
            return self.pad_out
        if addr == R.DBG_PADOE:
            return self.pad_oe
        if addr == R.DBG_CFGINFO:
            return (R.VERSION << 24) | (self.imem_size << 16) | (self.n_sm << 8) | self.fifo_depth
        if addr == R.INTR:
            return self.intr()
        if addr == R.INTE:
            return self.inte
        if addr == R.SYSCFG:
            return self.syscfg
        if addr == R.PAD_OUT_INV:
            return self.out_inv
        if addr == R.PAD_OE_INV:
            return self.oe_inv
        if addr == R.CRC_ROUTE:
            return (self.crc_route | (self.aux.vpin_out << 16)) if self.crc_route else 0
        if addr == R.CRC_AUX:
            return self.aux.crc_reg if self.crc_route else 0
        if addr == R.CRC_REG:
            return self.crc_reg
        if addr == R.CRC_CTRL:
            return self.crc_ctrl | (self.vpin_out << 16)
        if addr == R.CODER_CTRL:
            return self.cod_ctrl
        if addr == R.PAD_IN_INV:
            return self.in_inv
        if addr == R.PIN_MATCH_B:
            return self.pin_match_b
        if addr == R.PIO_COMPAT:
            return self.pio_compat
        if addr == R.MRX_CLOCK:
            return self.mrx_clock
        if addr == R.PIN_MATCH:
            return self.pin_match
        if addr == R.PINS:
            return pins
        if addr == R.ID:
            return R.ID_VALUE
        if addr == R.IMEM_PTR:
            return self.imem_ptr | (self.imem_mask << R.IMEM_PTR_MASK_LSB)
        return 0

    def _bus_write(self, addr, data, host):
        i, off = self._sm_of(addr)
        if i is not None:
            f = self.fifo[i]
            if off == R.SM_CLKDIV:
                host[("clkdiv", i)] = data & R.CLKDIV_WMASK
            elif off == R.SM_EXECCTRL:
                extra = R.EXECCTRL_OUT_WMASK if self.pio_compat & 1 else 0
                host[("execctrl", i)] = data & (R.EXECCTRL_WMASK | extra)
            elif off == R.SM_SHIFTCTRL:
                host[("shiftctrl", i)] = data & R.SHIFTCTRL_WMASK
            elif off == R.SM_INSTR:
                host["force_instr"] = (i, data & 0xFFFF)
            elif off == R.SM_PINCTRL:
                host[("pinctrl", i)] = data
            elif off == R.SM_TXF:
                host["txf_wr"] = i
                if f.tx_full:
                    host["fdebug_set"] = 1 << (R.FDEBUG_TXOVER_LSB + i)
                else:
                    host["tx_push"] = (i, data)
            elif off == R.SM_EXTCTRL:
                host[("extctrl", i)] = data & R.EXTCTRL_WMASK
            elif off == R.SM_WDT_LIMIT:
                host[("wdt_limit", i)] = data & 0xFFFFFF
            return
        mask = _mask(self.n_sm)
        if addr == R.CTRL:
            host["sm_enable"] = data & mask
            host["sm_restart"] = (data >> R.CTRL_SM_RESTART_LSB) & mask
            host["clkdiv_restart"] = (data >> R.CTRL_CLKDIV_RESTART_LSB) & mask
        elif addr == R.FDEBUG:
            host["fdebug_clear"] = data
        elif addr == R.IRQ:
            host["irq_clear"] = data & 0xFF
        elif addr == R.IRQ_FORCE:
            host["irq_force"] = data & 0xFF
        elif addr == R.INPUT_SYNC_BYPASS:
            host["sync_bypass"] = data & 0xFFFF
        elif addr == R.INTE:
            host["inte"] = data & R.INTE_WMASK
        elif addr == R.SYSCFG:
            host["syscfg"] = data & R.SYSCFG_WMASK
        elif addr == R.PAD_OUT_INV:
            host["out_inv"] = data & 0xFFFF
        elif addr == R.PAD_OE_INV:
            host["oe_inv"] = data & 0xFF
        elif addr in (R.CRC_POLY_A, R.CRC_POLY_B):
            host[("crc_poly", int(addr == R.CRC_POLY_B))] = data
        elif addr in (R.CRC_RES_A, R.CRC_RES_B):
            host[("crc_res", int(addr == R.CRC_RES_B))] = data
        elif addr in (R.CRC_INIT_A, R.CRC_INIT_B):
            host[("crc_seed", int(addr == R.CRC_INIT_B))] = data
        elif addr == R.CRC_ROUTE:
            host["crc_route"] = data & mask
        elif addr == R.CRC_CTRL:
            host["crc_ctrl"] = data & R.CRC_CTRL_WMASK
        elif addr == R.CODER_CTRL:
            host["cod_ctrl"] = data & R.CODER_CTRL_WMASK
        elif addr == R.PAD_IN_INV:
            host["in_inv"] = data & 0xFFFF
        elif addr == R.PIN_MATCH_B:
            host["pin_match_b"] = data & MASK32
        elif addr == R.PIO_COMPAT:
            host["pio_compat"] = data & R.PIO_COMPAT_WMASK
        elif addr == R.MRX_CLOCK:
            host["mrx_clock"] = 2 if data == 2 else data & 1
        elif addr == R.PIN_MATCH:
            host["pin_match"] = data & MASK32
        elif addr == R.IMEM_PTR:
            host["imem_ptr"] = (data % self.imem_size,
                                (data >> R.IMEM_PTR_MASK_LSB) & ((1 << self.n_sm) - 1))
        elif addr == R.IMEM_DATA:
            host["imem_write"] = data & 0xFFFF

    # ------------------------------------------------- conveniences for tests
    def write(self, addr, data, pads_in=0):
        self.step(pads_in, ("w", addr, data))
        if R.is_sequenced(addr, self.n_sm):         # give the sequencer its two clocks
            self.step(pads_in)
            self.step(pads_in)

    def read(self, addr, pads_in=0):
        return self.step(pads_in, ("r", addr))

    def snapshot(self):
        """All architectural state, for lockstep comparison against the RTL."""
        d = {"irq": self.irq, "pad_out": self.pads_out, "pad_oe": self.pads_oe,
             "fdebug": self.fdebug, "sm_enable": self.sm_enable,
             "imem_ptr": self.imem_ptr | (self.imem_mask << R.IMEM_PTR_MASK_LSB),
             "crc": self.crc, "crc_reg": self.crc_reg, "crc_was_en": int(self.crc_was_en),
             "crc_seed": tuple(self.crc_seed), "crc_ctrl": self.crc_ctrl,
             "vpin_out": self.vpin_out, "crc_owner": self.crc_owner,
             "mrx": self.mrx + (self.mrx_n1, self.mrx_valid, self.mrx_bit),
             "irq_pin_en": (self.syscfg >> R.SYSCFG_IRQ_PIN_EN_LSB) & 1,
             "pin_match": self.pin_match, "match_q": self.match_q}
        for sm in self.sm:
            i = sm.index
            f = self.fifo[i]
            for k in ("pc", "x", "y", "isr", "osr", "isr_cnt", "osr_cnt", "delay",
                      "exec_instr", "wdt_cnt", "wdt_limit", "div_cnt", "div_frac", "sync_prev",
                      "cod_rx_level", "cod_rx_run", "cod_tx_level", "cod_tx_run", "cod_tx_flip"):
                d[f"sm{i}.{k}"] = getattr(sm, k)
            for k in ("exec_valid", "forced", "phase"):
                d[f"sm{i}.{k}"] = int(getattr(sm, k))
            d[f"sm{i}.tx"] = list(f.tx)
            d[f"sm{i}.rx"] = list(f.rx)
        return d
