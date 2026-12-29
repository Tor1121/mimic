"""Host-side driver: what software talking to a Mimic chip calls.

`Host` only needs an object with `write(addr, data)` and `read(addr)`. The same
code therefore drives the Python model (`ModelBus` below), the RTL in
simulation, and the real chip over SPI. The method names follow the pico-sdk
PIO API where an equivalent exists, so PIO init code ports almost line by line.
"""

from . import isa
from . import regs as R


def _check(value, maximum, name):
    # In MicroPython a bool is not an int, and many settings are given as one.
    if not isinstance(value, (int, bool)) or not 0 <= value <= maximum:
        raise ValueError("%s must be an integer in 0..%d" % (name, maximum))


class SMConfig:
    """Configuration of one state machine (the pico-sdk `pio_sm_config`)."""

    def __init__(self):
        self.clkdiv = R.CLKDIV_RESET
        self.execctrl = R.EXECCTRL_RESET
        self.shiftctrl = R.SHIFTCTRL_RESET
        self.pinctrl = R.PINCTRL_RESET & ~(7 << R.PINCTRL_SET_COUNT_LSB)
        self.extctrl = R.EXTCTRL_RESET
        self.wdt_limit = 0

    @classmethod
    def for_program(cls, prog):
        """Default config of an assembled program: wrap and side-set."""
        c = cls()
        c.set_wrap(prog.wrap_target, prog.wrap)
        c.set_sideset(prog.sideset_size, prog.sideset_opt, prog.sideset_pindirs)
        return c

    def _field(self, reg, lsb, width, value):
        mask = ((1 << width) - 1) << lsb
        _check(value, (1 << width) - 1, reg)
        setattr(self, reg, (getattr(self, reg) & ~mask) | (value << lsb))
        return self

    def set_out_pins(self, base, count):
        self._field("pinctrl", R.PINCTRL_OUT_BASE_LSB, 5, base)
        return self._field("pinctrl", R.PINCTRL_OUT_COUNT_LSB, 6, count)

    def set_out_special(self, sticky, has_enable_pin, enable_pin_index):
        """As in the SDK, the index selects a data bit, not a pad number.
        Call host.pio_compat() before installing this configuration."""
        self._field("execctrl", R.EXECCTRL_OUT_EN_SEL_LSB, 5, enable_pin_index)
        self._field("execctrl", R.EXECCTRL_INLINE_OUT_EN_LSB, 1, has_enable_pin)
        return self._field("execctrl", R.EXECCTRL_OUT_STICKY_LSB, 1, sticky)

    def set_set_pins(self, base, count):
        self._field("pinctrl", R.PINCTRL_SET_BASE_LSB, 5, base)
        return self._field("pinctrl", R.PINCTRL_SET_COUNT_LSB, 3, count)

    def set_in_pins(self, base):
        return self._field("pinctrl", R.PINCTRL_IN_BASE_LSB, 5, base)

    def set_sideset_pins(self, base):
        return self._field("pinctrl", R.PINCTRL_SIDESET_BASE_LSB, 5, base)

    def set_sideset(self, bit_count, optional=False, pindirs=False):
        """bit_count includes the enable bit when `optional` is set."""
        self._field("pinctrl", R.PINCTRL_SIDESET_COUNT_LSB, 3, bit_count)
        self._field("execctrl", R.EXECCTRL_SIDE_EN_LSB, 1, optional)
        return self._field("execctrl", R.EXECCTRL_SIDE_PINDIR_LSB, 1, pindirs)

    def set_jmp_pin(self, pin):
        return self._field("execctrl", R.EXECCTRL_JMP_PIN_LSB, 5, pin)

    def set_wrap(self, wrap_target, wrap):
        self._field("execctrl", R.EXECCTRL_WRAP_BOTTOM_LSB, 5, wrap_target)
        return self._field("execctrl", R.EXECCTRL_WRAP_TOP_LSB, 5, wrap)

    def set_in_shift(self, shift_right, autopush, push_threshold):
        _check(push_threshold, 32, "push threshold")
        self._field("shiftctrl", R.SHIFTCTRL_IN_SHIFTDIR_LSB, 1, shift_right)
        self._field("shiftctrl", R.SHIFTCTRL_AUTOPUSH_LSB, 1, autopush)
        return self._field("shiftctrl", R.SHIFTCTRL_PUSH_THRESH_LSB, 5, push_threshold & 0x1F)

    def set_out_shift(self, shift_right, autopull, pull_threshold):
        _check(pull_threshold, 32, "pull threshold")
        self._field("shiftctrl", R.SHIFTCTRL_OUT_SHIFTDIR_LSB, 1, shift_right)
        self._field("shiftctrl", R.SHIFTCTRL_AUTOPULL_LSB, 1, autopull)
        return self._field("shiftctrl", R.SHIFTCTRL_PULL_THRESH_LSB, 5, pull_threshold & 0x1F)

    def set_fifo_join(self, mode):
        """mode: 'none', 'tx' (8-deep TX, no RX) or 'rx' (8-deep RX, no TX)."""
        if mode not in ("none", "tx", "rx"):
            raise ValueError("FIFO join must be none, tx or rx")
        self._field("shiftctrl", R.SHIFTCTRL_FJOIN_TX_LSB, 1, int(mode == "tx"))
        return self._field("shiftctrl", R.SHIFTCTRL_FJOIN_RX_LSB, 1, int(mode == "rx"))

    def set_mov_status(self, rx, n):
        self._field("execctrl", R.EXECCTRL_STATUS_SEL_LSB, 1, rx)
        return self._field("execctrl", R.EXECCTRL_STATUS_N_LSB, 4, n)

    def set_clkdiv_int_frac(self, div_int, div_frac=0):
        _check(div_int, 65535, "integer divider")
        _check(div_frac, 255, "fractional divider")
        if div_int == 0 and div_frac:
            raise ValueError("a whole part of 0 means 65,536 and takes no fraction")
        self.clkdiv = (div_int << 16) | (div_frac << 8)
        return self

    def set_clkdiv(self, div):
        """Divider as a real number, 1.0 <= div <= 65536.0, in steps of 1/256."""
        if not isinstance(div, (int, float)) or not 1 <= div <= 65536:
            raise ValueError("clock divider must be between 1 and 65536")
        fixed = round(div * 256)
        return self.set_clkdiv_int_frac((fixed >> 8) & 0xFFFF, fixed & 0xFF)

    # ---- Mimic extensions ---------------------------------------------------
    def set_host_width(self, bits, rx_top=False):
        """Bytes the host moves per FIFO word over SPI: 32, 16 or 8 bits.

        A narrow word written to TX is repeated to fill 32 bits, so it is at
        the right end whichever way the program shifts. A narrow read of RX
        takes the low bytes, or the top ones with `rx_top` (where data ends up
        when the program shifts right)."""
        if bits not in (8, 16, 32):
            raise ValueError("host width must be 8, 16 or 32 bits")
        self._field("extctrl", R.EXTCTRL_HOSTRX_TOP_LSB, 1, rx_top)
        return self._field("extctrl", R.EXTCTRL_HOSTW_LSB, 2, {32: 0, 8: 1, 16: 2}[bits])

    def set_tx_peek(self, on=True):
        """Enable PULL PEEK. It waits for a TX word and copies it to the
        OSR without consuming it. Use with autopull off to keep that word
        in the FIFO until an ordinary PULL."""
        return self._field("extctrl", R.EXTCTRL_TX_PEEK_LSB, 1, on)

    def set_tx_link(self, on=True):
        """Feed this machine's TX FIFO from the RX FIFO of the machine before
        it, a word a clock, with no host in between. The machines form a
        chain, 0 to 3: machine 0 has none before it and its bit does nothing. The host can still write the TX FIFO and read that RX FIFO;
        the link waits for a clock in which it does."""
        return self._field("extctrl", R.EXTCTRL_TXLINK_LSB, 1, on)

    def set_edgesync(self, on=True):
        """The clock divider follows the edges of the first IN pin: at each
        one it is put half a period before its next tick."""
        return self._field("extctrl", R.EXTCTRL_EDGESYNC_LSB, 1, on)

    def set_status_irq(self, flag=None):
        """STATUS (MOV x, STATUS and friends) is all-ones also while IRQ
        flag `flag` (4 to 7) is raised: another machine, or the host, can
        make this machine's "FIFO not ready" test come out "not ready". With
        N = 0 the test is the flag alone. None switches it off."""
        if flag is None:
            return self._field("extctrl", R.EXTCTRL_STATIRQ_LSB, 1, 0)
        if not 4 <= flag <= 7:
            raise ValueError("the STATUS flag is one of IRQ flags 4 to 7")
        self._field("extctrl", R.EXTCTRL_STATIRQ_SEL_LSB, 2, flag - 4)
        return self._field("extctrl", R.EXTCTRL_STATIRQ_LSB, 1, 1)

    def set_coder(self, on=True):
        """One-bit IN PINS and OUT PINS of this machine go through its line
        coder (Host.coder_config has the settings)."""
        return self._field("extctrl", R.EXTCTRL_CODER_LSB, 1, on)

    def set_crc(self, on=True):
        """Pass this machine's one-bit IN and OUT through the CRC unit."""
        return self._field("extctrl", R.EXTCTRL_CRC_LSB, 1, on)

    def set_watchdog(self, vector, log2_ticks):
        """Jump to `vector` after 2**log2_ticks ticks stalled on a WAIT or IRQ wait."""
        _check(log2_ticks, 23, "watchdog exponent")
        _check(vector, 31, "watchdog vector")
        self._field("extctrl", R.EXTCTRL_WDT_EXACT_LSB, 1, 0)
        self._field("extctrl", R.EXTCTRL_WDT_EN_LSB, 1, 1)
        self._field("extctrl", R.EXTCTRL_WDT_VEC_LSB, 5, vector)
        return self._field("extctrl", R.EXTCTRL_WDT_LOG2_LSB, 5, log2_ticks)

    def set_watchdog_ticks(self, vector, ticks):
        """Jump to `vector` on stalled tick `ticks` (1 to 2**24 inclusive)."""
        _check(vector, 31, "watchdog vector")
        isa._field("watchdog ticks", ticks, 1 << 24, 1)
        self._field("wdt_limit", 0, 24, ticks - 1)
        self.set_watchdog(vector, 0)
        return self._field("extctrl", R.EXTCTRL_WDT_EXACT_LSB, 1, 1)


class Host:
    def __init__(self, bus, n_sm=4):
        self.bus = bus
        self.n_sm = n_sm
        self._enable = 0
        self._read_guards = [()] * n_sm
        self._crc_routed = False
        self._crc_used = False
        self._second_match = False
        self._rx48 = False
        self._pio_options = 0

    def pio_compat(self, outputs=True, mov=False, ignore_delay=False, pad_inputs=False,
                   input_stage=False, *, measured=False, v0=False):
        """Choose the block-wide options before loading programs.

        outputs enables EXECCTRL[23:17]. Turning it off clears those fields.
        mov makes reserved MOV operation 3 both invert and reverse.
        ignore_delay skips delay on an instruction forced by the host.
        pad_inputs makes unavailable GPIO inputs read zero instead of virtual
        signals. Leave this off for programs using the CRC or match inputs.
        input_stage delays the PIO inputs by one more core clock for
        RP2040 feedback timing. Leave it off for the original wire programs.
        measured selects MOV PINS gating, ordinary FIFO transfers with
        nonzero low bits (unless TX_PEEK), PC-based INSTR readback,
        EXEC child status and the measured interrupt and delay rules.
        v0 ignores MOV PINDIRS and WAIT JMPPIN. Leave this clear for
        programs that use these extensions. Change modes at reset or
        with every machine stopped and restarted.
        """
        value = (int(bool(outputs)) << R.PIO_COMPAT_OUTPUTS_LSB |
                 int(bool(mov)) << R.PIO_COMPAT_MOV_LSB |
                 int(bool(ignore_delay)) << R.PIO_COMPAT_IGNORE_DELAY_LSB |
                 int(bool(pad_inputs)) << R.PIO_COMPAT_PAD_INPUTS_LSB |
                 int(bool(input_stage)) << R.PIO_COMPAT_INPUT_STAGE_LSB |
                 int(bool(measured)) << R.PIO_COMPAT_MEASURED_LSB |
                 int(bool(v0)) << R.PIO_COMPAT_V0_LSB)
        self.bus.write(R.PIO_COMPAT, value)
        self._pio_options = value

    # ---- programs ---------------------------------------------------------
    def load_program(self, prog, sm=None, offset=0):
        """Write a program into the instruction memory of machine `sm` (a
        number, several, or None for all of them, which is how PIO's single
        shared memory looks). Each machine has 32 words of its own."""
        words = prog.instructions if hasattr(prog, "instructions") else list(prog)
        _check(offset, R.IMEM_WORDS - 1, "program offset")
        if offset + len(words) > R.IMEM_WORDS:
            raise ValueError(f"{len(words)} instructions at {offset} do not fit in {R.IMEM_WORDS} words")
        sms = range(self.n_sm) if sm is None else [sm] if isinstance(sm, int) else sm
        mask = 0
        for i in sms:
            _check(i, self.n_sm - 1, "machine")
            if mask & (1 << i):
                raise ValueError("duplicate machine")
            mask |= 1 << i
        if not mask:
            raise ValueError("select at least one machine")
        for w in words:
            _check(w, 0xffff, "instruction")
        self.bus.write(R.IMEM_PTR, (mask << R.IMEM_PTR_MASK_LSB) | offset)
        for w in words:
            self.bus.write(R.IMEM_DATA, w)
        return offset

    def read_program(self, sm, count, offset=0):
        """Read back `count` instructions from a machine's memory. The memory
        has no read port of its own: this points the (stopped) machine's
        program counter at each word and reads the instruction it fetches.
        This changes the PC, leaving it on the last instruction read.
        Configure the stopped machine through this Host so it can suspend
        autopull and mandatory side-set during the forced jumps."""
        _check(sm, self.n_sm - 1, "machine")
        _check(offset, R.IMEM_WORDS - 1, "program offset")
        _check(count, R.IMEM_WORDS - offset, "instruction count")
        out = []
        saved = []
        try:
            if count:
                for addr, mask in self._read_guards[sm]:
                    value = self.bus.read(addr)
                    saved.append((addr, value))
                    self.bus.write(addr, value & ~mask)
            for a in range(offset, offset + count):
                self.bus.write(R.sm_reg(sm, R.SM_INSTR), a)          # jmp a
                self.bus.read(R.sm_reg(sm, R.SM_ADDR))               # the jump takes a clock
                out.append(self.bus.read(R.sm_reg(sm, R.SM_INSTR)))
        finally:
            for addr, value in reversed(saved):
                self.bus.write(addr, value)
        return out

    # ---- state machine set-up ----------------------------------------------
    def sm_set_config(self, sm, cfg):
        _check(sm, self.n_sm - 1, "machine")
        self.bus.write(R.sm_reg(sm, R.SM_CLKDIV), cfg.clkdiv)
        self.bus.write(R.sm_reg(sm, R.SM_EXECCTRL), cfg.execctrl)
        self.bus.write(R.sm_reg(sm, R.SM_SHIFTCTRL), cfg.shiftctrl)
        self.bus.write(R.sm_reg(sm, R.SM_PINCTRL), cfg.pinctrl)
        if cfg.extctrl & (1 << R.EXTCTRL_WDT_EXACT_LSB):
            self.bus.write(R.sm_reg(sm, R.SM_WDT_LIMIT), cfg.wdt_limit)
        self.bus.write(R.sm_reg(sm, R.SM_EXTCTRL), cfg.extctrl)
        # A forced JMP has zero side data (optional side-set is off).
        # Keep the original bus sequence when no field needs suspending.
        guards = []
        pull = 1 << R.SHIFTCTRL_AUTOPULL_LSB
        side = 7 << R.PINCTRL_SIDESET_COUNT_LSB
        if cfg.shiftctrl & pull:
            guards.append((R.sm_reg(sm, R.SM_SHIFTCTRL), pull))
        if cfg.pinctrl & side and not cfg.execctrl & (1 << R.EXECCTRL_SIDE_EN_LSB):
            guards.append((R.sm_reg(sm, R.SM_PINCTRL), side))
        self._read_guards[sm] = guards
        self._crc_used |= bool(cfg.extctrl >> R.EXTCTRL_CRC_LSB & 1)

    def sm_init(self, sm, cfg, initial_pc=0):
        """Reset a state machine to a known state with a configuration."""
        _check(sm, self.n_sm - 1, "machine")
        _check(initial_pc, R.IMEM_WORDS - 1, "initial PC")
        self.set_enabled(1 << sm, False)
        self.sm_set_config(sm, cfg)
        self.sm_clear_fifos(sm, cfg.shiftctrl)
        self.bus.write(R.FDEBUG, 0x11111111 << sm)
        self.sm_restart(1 << sm)
        self.clkdiv_restart(1 << sm)
        self.sm_exec(sm, isa.encode_jmp(isa.JMP_ALWAYS, initial_pc))

    def clear(self):
        """Put back everything a script can have set, so that scripts may
        follow one another in any order: every machine stopped and
        configured as after reset (which also unlinks its FIFOs and empties
        them), the pads let go, the settings shared by all machines at
        their reset values, the IRQ flags down.

        It is not a reset: the program memories and the CRC unit's
        parameters keep what they hold, which is harmless, because nothing
        uses them until a script has loaded its own. The page pins also
        retain their value. The first program page request on each
        machine after clear must supply all five bits (pins 27 to 31)."""
        # A minimal read/write bus can spend the required clocks on
        # harmless reads. Keep the usual idle timing on buses with idle().
        def wait_clocks(count):
            idle = getattr(self.bus, "idle", None)
            if idle is not None:
                idle(count)
            else:
                for _ in range(count):
                    self.bus.read(R.CTRL)

        every = (1 << self.n_sm) - 1
        self.set_enabled(every, False)
        # Board drivers can start streams directly, even with a plain Host.
        # Cancel pending words too (ordinary TX can have RUN clear already).
        # SpiBus and StoreBus track the writes so an unused store costs
        # no extra bus clocks. Untracked buses always drain.
        if getattr(self.bus, "_stream_tx", True):
            self.bus.write(R.STREAM_TX, 0)
        if getattr(self.bus, "_stream_rx", True):
            self.bus.write(R.STREAM_RX, 0)
        # A page swap holds a machine even when stopped. Drain the current
        # swap and up to four pending ones before forcing any instructions.
        if getattr(self.bus, "_pages_used", True):
            for _ in range(64):
                # RTL zero-extends the machine mask. An open SPI link
                # reading all ones cannot be reporting a page swap.
                # Continue best-effort cleanup after a failed ID probe.
                busy = self.bus.read(R.PAGE_LOAD)
                if busy == 0 or busy == 0xffffffff:
                    break
                wait_clocks(16)
            else:
                raise TimeoutError("page load still busy during clear")
        if self._pio_options:
            self.pio_compat(False)
        if self._second_match:    # keep the old sequence of bus clocks until first use
            self.pin_match(second=True)
        if self._crc_routed or self._crc_used:
            # Only its owner can switch a CRC unit off. A machine stopped in
            # the middle of a message would keep it, and the next script's
            # CRC would come out wrong. So each stopped machine makes one
            # control write, which releases both units.
            cfg = SMConfig().set_set_pins(R.VPIN_CRC_LSB, R.VPIN_CRC_COUNT).set_crc()
            for sm in range(self.n_sm):
                self.sm_init(sm, cfg)
                self.sm_exec(sm, isa.encode_set(isa.SET_PINS, 0))
            wait_clocks(1)
            if self._crc_routed:
                self.crc_route(0)
            self._crc_used = False
        for reg in (R.SYSCFG, R.INTE, R.INPUT_SYNC_BYPASS, R.PAD_OUT_INV, R.PAD_OE_INV, R.PAD_IN_INV,
                    R.CODER_CTRL, R.CRC_CTRL, R.PIN_MATCH):
            self.bus.write(reg, 0)
        if self._rx48:
            self.manchester_rx_clock(40)
        self._crc_ctrl = 0
        for sm in range(self.n_sm):
            self.sm_init(sm, SMConfig())
        self.sm_set_pindirs(0, 0, 0xFF)                 # the pads' latches belong to no machine: any one can clear them
        self.sm_set_pins(0, 0, 0xFFFF)
        self.sm_init(0, SMConfig())
        self.bus.write(R.IRQ, 0xFF)

    def sm_clear_fifos(self, sm, shiftctrl=None):
        _check(sm, self.n_sm - 1, "machine")
        addr = R.sm_reg(sm, R.SM_SHIFTCTRL)
        if shiftctrl is None:
            shiftctrl = self.bus.read(addr)
        self.bus.write(addr, shiftctrl ^ (1 << R.SHIFTCTRL_FJOIN_RX_LSB))
        self.bus.write(addr, shiftctrl)

    def set_enabled(self, mask, enabled=True):
        _check(mask, (1 << self.n_sm) - 1, "machine mask")
        self._enable = (self._enable | mask) if enabled else (self._enable & ~mask)
        self.bus.write(R.CTRL, self._enable)

    def enable_in_sync(self, mask):
        """Enable several machines on the same clock edge with aligned dividers."""
        _check(mask, (1 << self.n_sm) - 1, "machine mask")
        self._enable |= mask
        self.bus.write(R.CTRL, self._enable | (mask << R.CTRL_CLKDIV_RESTART_LSB))

    def sm_restart(self, mask):
        _check(mask, (1 << self.n_sm) - 1, "machine mask")
        self.bus.write(R.CTRL, self._enable | (mask << R.CTRL_SM_RESTART_LSB))

    def clkdiv_restart(self, mask):
        _check(mask, (1 << self.n_sm) - 1, "machine mask")
        self.bus.write(R.CTRL, self._enable | (mask << R.CTRL_CLKDIV_RESTART_LSB))

    def sm_exec(self, sm, instr):
        _check(sm, self.n_sm - 1, "machine")
        _check(instr, 0xffff, "instruction")
        self.bus.write(R.sm_reg(sm, R.SM_INSTR), instr)

    def sm_exec_stalled(self, sm):
        _check(sm, self.n_sm - 1, "machine")
        return bool(self.bus.read(R.sm_reg(sm, R.SM_EXECCTRL)) >> 31)

    def sm_set_pins(self, sm, values, mask, dirs=False):
        """Set pin levels (or directions) with exec'd SET instructions, five pins
        at a time, the way the pico-sdk does it."""
        _check(sm, self.n_sm - 1, "machine")
        _check(mask, 0xffffffff, "pin mask")
        addr = R.sm_reg(sm, R.SM_PINCTRL)
        saved = self.bus.read(addr)
        # A sticky SET would keep driving after the old pin map is
        # restored. Match the SDK helper: release the old claim first,
        # then restore the mode. No extra bus cycles on legacy images.
        exec_addr = R.sm_reg(sm, R.SM_EXECCTRL)
        sticky = 1 << R.EXECCTRL_OUT_STICKY_LSB
        saved_exec = self.bus.read(exec_addr) if self._pio_options & 1 else 0
        if saved_exec & sticky:
            self.bus.write(exec_addr, saved_exec & ~sticky)
        dest = isa.SET_PINDIRS if dirs else isa.SET_PINS
        pin = 0
        while mask >> pin:
            if not (mask >> pin) & 1:
                pin += 1
                continue
            count = 0
            while count < 5 and (mask >> (pin + count)) & 1:
                count += 1
            self.bus.write(addr, (count << R.PINCTRL_SET_COUNT_LSB)
                           | (pin << R.PINCTRL_SET_BASE_LSB))
            self.sm_exec(sm, isa.encode_set(dest, (values >> pin) & ((1 << count) - 1)))
            pin += count
        self.bus.write(addr, saved)
        if saved_exec & sticky:
            self.bus.write(exec_addr, saved_exec)

    def sm_set_pindirs(self, sm, dirs, mask):
        self.sm_set_pins(sm, dirs, mask, dirs=True)

    # ---- data -----------------------------------------------------------------
    def put(self, sm, word):
        _check(sm, self.n_sm - 1, "machine")
        self.bus.write(R.sm_reg(sm, R.SM_TXF), word)

    def get(self, sm):
        _check(sm, self.n_sm - 1, "machine")
        # An empty queue gives 0, so ask rx_empty() first to tell it from a word.
        return self.bus.read(R.sm_reg(sm, R.SM_RXF))

    def fstat(self):
        return self.bus.read(R.FSTAT)

    def tx_full(self, sm):
        _check(sm, self.n_sm - 1, "machine")
        return bool((self.fstat() >> (R.FSTAT_TXFULL_LSB + sm)) & 1)

    def tx_empty(self, sm):
        _check(sm, self.n_sm - 1, "machine")
        return bool((self.fstat() >> (R.FSTAT_TXEMPTY_LSB + sm)) & 1)

    def rx_empty(self, sm):
        _check(sm, self.n_sm - 1, "machine")
        return bool((self.fstat() >> (R.FSTAT_RXEMPTY_LSB + sm)) & 1)

    def pin_match(self, levels=None, second=False):
        """Pin 26 (30 for the second comparison) reads 1 when each named pad had
        its level a clock ago: a program can then `wait` or `jmp pin` on a
        combination of pads. An empty selection reads zero."""
        _check(second, 1, "second pin match")
        mask = value = 0
        for pad, level in (levels or {}).items():
            if not isinstance(pad, int) or not 0 <= pad < R.N_PADS:
                raise ValueError("pad %r must be an integer in 0..%d" % (pad, R.N_PADS - 1))
            _check(level, 1, "pin match level")
            mask |= 1 << pad
            value |= (1 if level else 0) << pad
        self.bus.write(R.PIN_MATCH_B if second else R.PIN_MATCH, (mask << R.PIN_MATCH_MASK_LSB) | value)
        if second:
            self._second_match = bool(mask)

    def crc_config(self, which, width, poly, residue=0, init_ones=False, send_inverted=False, init=None):
        """Set up parameter set `which` (0 = A, 1 = B) of the CRC unit for a
        CRC of `width` bits with polynomial `poly` (as usually written, without
        its top term: 0x8005 for CRC-16). `residue` is what the register holds
        after a good message including its CRC; CRC_OK compares with it.
        Supply a width-bit `init` for a particular start value. Otherwise
        the register starts at zero, or all ones with `init_ones`.
        Call for both sets before using either: they share CRC_CTRL."""
        _check(which, 1, "CRC parameter set")
        isa._field("CRC width", width, 32, 1)
        _check(poly, (1 << width) - 1, "CRC polynomial")
        if not poly & 1:
            raise ValueError("CRC polynomial must be odd (include the constant term)")
        _check(residue, (1 << width) - 1, "CRC residue")
        _check(init_ones, 1, "init_ones")
        _check(send_inverted, 1, "send_inverted")
        if init is not None:
            _check(init, (1 << width) - 1, "CRC seed")
        if init is not None and init_ones:
            raise ValueError("init must fit the width and cannot be combined with init_ones")
        shift = 32 - width
        self.bus.write(R.CRC_POLY_B if which else R.CRC_POLY_A, (poly << shift) & 0xFFFFFFFF)
        self.bus.write(R.CRC_RES_B if which else R.CRC_RES_A, (residue << shift) & 0xFFFFFFFF)
        if init is not None:
            self.bus.write(R.CRC_INIT_B if which else R.CRC_INIT_A, init << shift)
        flags = int(init_ones) | (int(send_inverted) << 1) | (int(init is not None) << 2)
        self._crc_ctrl = (getattr(self, "_crc_ctrl", 0) & ~(7 << (8 * which))) | (flags << (8 * which))
        self.bus.write(R.CRC_CTRL, self._crc_ctrl)

    def manchester_rx_clock(self, mhz, *, follow=False):
        """Select the 10BASE-T receive window. Set the board clock separately."""
        _check(follow, 1, "clock tracking")
        if mhz not in (40, 48):
            raise ValueError("the receive clock must be 40 or 48 MHz")
        if follow and mhz != 48:
            raise ValueError("clock tracking is for 48 MHz")
        flag = 2 if follow else int(mhz == 48)
        self.bus.write(R.MRX_CLOCK, flag)
        if self.bus.read(R.MRX_CLOCK) != flag:
            raise RuntimeError("disable the receiver before changing its clock setting")
        self._rx48 = bool(flag)

    def coder_config(self, nrzi=True, stuff=6, idle=0, pair=None, manchester=False, levels=False):
        """Settings of the machines' line coders: NRZI or plain levels, a
        stuff bit after `stuff` ones (0: none), the level of the first line
        when idle, and the pad of a pair's first line, for pin 27 ("the pair
        is driven": not both of its lines low). manchester: a sent bit takes
        two ticks, the pair inverted for the second (a 1 is low, then high,
        on the first line); NRZI then does not apply. levels (with nrzi off):
        the bits are levels, and a stuff bit, the opposite level, comes
        after `stuff` bits that each equal the one before, of either kind
        (CAN: stuff=4, five equal bits); the receiving side does not treat
        two low IN pins as an end, and starts afresh, at the idle level,
        while its machine is stalled in a WAIT."""
        _check(stuff, 7, "stuff count")
        _check(idle, 1, "idle level")
        _check(nrzi, 1, "NRZI")
        _check(manchester, 1, "Manchester")
        _check(levels, 1, "levels")
        if pair is not None:
            _check(pair, 15, "pair base")
        v = (int(nrzi) << R.CODER_NRZI_LSB) | (stuff << R.CODER_STUFF_LSB) | (int(idle) << R.CODER_IDLE_LSB)
        v |= (int(manchester) << R.CODER_MANCH_LSB) | (int(levels) << R.CODER_LEVELS_LSB)
        if pair is not None:
            v |= (1 << R.CODER_PAIR_EN_LSB) | (pair << R.CODER_PAIR_LSB)
        self.bus.write(R.CODER_CTRL, v)

    def crc_route(self, mask):
        """Move the selected machines to the second CRC while both units are idle."""
        _check(mask, (1 << self.n_sm) - 1, "CRC machine mask")
        self.bus.write(R.CRC_ROUTE, mask)
        if self.bus.read(R.CRC_ROUTE) & 15 != mask:
            raise ValueError("CRC route is busy")
        self._crc_routed = bool(mask)

    def crc_value(self, width=32, aux=False):
        """The CRC register, as a `width`-bit number."""
        isa._field("CRC width", width, 32, 1)
        _check(aux, 1, "auxiliary CRC")
        return self.bus.read(R.CRC_AUX if aux else R.CRC_REG) >> (32 - width)

    def tx_level(self, sm):
        _check(sm, self.n_sm - 1, "machine")
        return (self.bus.read(R.FLEVEL) >> (8 * sm)) & 0xF

    def rx_level(self, sm):
        _check(sm, self.n_sm - 1, "machine")
        return (self.bus.read(R.FLEVEL) >> (8 * sm + 4)) & 0xF

    def put_blocking(self, sm, word, timeout=1_000_000):
        for _ in range(timeout):
            if not self.tx_full(sm):
                return self.put(sm, word)
        raise TimeoutError("TX FIFO stayed full")

    def get_blocking(self, sm, timeout=1_000_000):
        for _ in range(timeout):
            if not self.rx_empty(sm):
                return self.get(sm)
        raise TimeoutError("RX FIFO stayed empty")


class ModelBus:
    """Connects `Host` to the Python model. Every bus access costs one clock.

    `pads` is a callable returning the 16-bit pad input value for the coming
    cycle; `trace`, if given, receives (cycle, pad_out, pad_oe) after each cycle.
    `mid`, if given, is called before `pads` and returns the pads as they are
    half a clock earlier, at the falling edge (the Manchester receiver takes a
    sample there too).
    """

    def __init__(self, model, pads=None, trace=None, mid=None):
        self.model = model
        self.pads = pads or (lambda: 0)
        self.trace = trace
        self.mid = mid

    def _step(self, bus):
        mid = self.mid() if self.mid is not None else None
        r = self.model.step(self.pads(), bus, mid)
        if self.trace is not None:
            self.trace(self.model.cycle, self.model.pads_out, self.model.pads_oe)
        return r

    def _narrow(self, addr):
        """(bytes per word, read top bytes) if `addr` is a FIFO whose host width
        is narrow, as the SPI interface of the chip treats it; else None."""
        if addr >= R.SM_BASE:
            i, off = divmod(addr - R.SM_BASE, R.SM_STRIDE)
            if i < self.model.n_sm and off in (R.SM_TXF, R.SM_RXF):
                n = {1: 1, 2: 2}.get(self.model.sm[i].hostw)
                if n:
                    return n, bool(self.model.sm[i].extctrl >> R.EXTCTRL_HOSTRX_TOP_LSB & 1)
        return None

    def write(self, addr, data):
        narrow = self._narrow(addr)
        if narrow:                       # a narrow word is repeated to fill 32 bits
            n = narrow[0]
            data = int.from_bytes((data & ((1 << 8 * n) - 1)).to_bytes(n, "little") * (4 // n),
                                  "little")
        self._step(("w", addr, data))
        if R.is_sequenced(addr):         # the register takes the word over two more clocks;
            self._step(None)             # consecutive SPI words are much further apart
            self._step(None)

    def read(self, addr):
        value = self._step(("r", addr))
        narrow = self._narrow(addr)
        if narrow:
            n, top = narrow
            value = (value >> (32 - 8 * n) if top else value) & ((1 << 8 * n) - 1)
        return value

    def idle(self, cycles=1):
        for _ in range(cycles):
            self._step(None)
