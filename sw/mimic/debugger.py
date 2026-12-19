"""One machine, through Host alone. See docs/debugger.md for timing and limits."""

from . import isa, regs as R


# SM_DBG_STATE. A forced instruction runs even with CTRL.ENABLE clear.
_FORCED = 1 << 27
_PHASE = 1 << 26
_EXEC = 1 << 25

# The high four pins always read zero. No IRQ or external wire is reserved.
_WAIT = isa.encode_wait(1, isa.WAIT_GPIO, 31)


class Debugger:
    """Attach to an existing Host without resetting or loading the machine."""

    def __init__(self, host, sm=0):
        if not isinstance(sm, int) or not 0 <= sm < host.n_sm:
            raise ValueError("invalid machine")
        self.host = host
        self.bus = host.bus
        self.sm = sm
        self.mask = 1 << sm

    def _read(self, offset):
        return self.bus.read(R.sm_reg(self.sm, offset))

    def _enable(self, enabled):
        # A newly attached Host's cached mask may not match the live chip.
        self.host._enable = self.bus.read(R.CTRL)
        if bool(self.host._enable & self.mask) != enabled:
            self.host.set_enabled(self.mask, enabled)

    def halt(self):
        """Disable normal fetch, leaving the PC, queues and outputs intact."""
        self._enable(False)
        return self.snapshot()

    def resume(self):
        """Continue at the current PC, with the current divider phase."""
        self._enable(True)

    def snapshot(self):
        """Read-only samples. The reads are successive, even when halted."""
        enabled = self.bus.read(R.CTRL) & self.mask
        pc = self._read(R.SM_ADDR)
        instr = self._read(R.SM_INSTR)
        state = self._read(R.SM_DBG_STATE)
        count = self._read(R.SM_PINCTRL) >> R.PINCTRL_SIDESET_COUNT_LSB
        optional = bool(self._read(R.SM_EXECCTRL) & (1 << R.EXECCTRL_SIDE_EN_LSB))
        levels = self.bus.read(R.FLEVEL) >> (8 * self.sm)
        return dict(sm=self.sm, enabled=bool(enabled), pc=pc, instr=instr,
                    asm=isa.disassemble(instr, count, optional),
                    x=self._read(R.SM_DBG_X), y=self._read(R.SM_DBG_Y),
                    isr=self._read(R.SM_DBG_ISR), osr=self._read(R.SM_DBG_OSR),
                    isr_count=state & 63, osr_count=(state >> 8) & 63,
                    delay=(state >> 16) & 31, exec_valid=bool(state & _EXEC),
                    phase=bool(state & _PHASE), forced=bool(state & _FORCED),
                    tx=levels & 15, rx=(levels >> 4) & 15,
                    pins=self.bus.read(R.PINS), padout=self.bus.read(R.DBG_PADOUT),
                    padoe=self.bus.read(R.DBG_PADOE))

    def _stopped(self, timeout):
        if not isinstance(timeout, int) or timeout < 1:
            raise ValueError("timeout must be a positive poll count")
        if self.bus.read(R.CTRL) & self.mask:
            raise RuntimeError("halt the machine first")
        if self.bus.read(R.PAGE_LOAD) & self.mask:
            raise RuntimeError("page swap in progress")
        state = self._read(R.SM_DBG_STATE)
        if state & _FORCED:
            raise RuntimeError("forced instruction still pending")
        if state & _PHASE:
            raise RuntimeError("resume to finish the IRQ wait")
        return state

    def _jump(self, addr):
        # Even a helper JMP can drive mandatory side-set and consume TX.
        # Suppress both, keeping FIFO join bits unchanged to avoid a flush.
        pins = self._read(R.SM_PINCTRL)
        shift = self._read(R.SM_SHIFTCTRL)
        side = pins & (7 << R.PINCTRL_SIDESET_COUNT_LSB)
        pull = shift & (1 << R.SHIFTCTRL_AUTOPULL_LSB)
        try:
            if side:
                self.bus.write(R.sm_reg(self.sm, R.SM_PINCTRL), pins & ~side)
            if pull:
                self.bus.write(R.sm_reg(self.sm, R.SM_SHIFTCTRL), shift & ~pull)
            self.host.sm_exec(self.sm, isa.encode_jmp(isa.JMP_ALWAYS, addr))
            self._read(R.SM_ADDR)  # allow a clock for the jump on a one-clock bus
        finally:
            if pull:
                self.bus.write(R.sm_reg(self.sm, R.SM_SHIFTCTRL), shift)
            if side:
                self.bus.write(R.sm_reg(self.sm, R.SM_PINCTRL), pins)

    def step(self, timeout=1000):
        """Execute one word. A timed-out force remains live until it completes."""
        state = self._stopped(timeout)
        instr = self._read(R.SM_INSTR)
        if not state & _EXEC:
            # A forced word doesn't increment PC. Install fall-through first,
            # so the chip can override it even with a branch to itself.
            pc = self._read(R.SM_ADDR)
            ctrl = self._read(R.SM_EXECCTRL)
            top = (ctrl >> R.EXECCTRL_WRAP_TOP_LSB) & 31
            bottom = (ctrl >> R.EXECCTRL_WRAP_BOTTOM_LSB) & 31
            self._jump(bottom if pc == top else (pc + 1) & 31)
        self.host.sm_exec(self.sm, instr)
        self._read(R.SM_ADDR)
        for _ in range(timeout):
            if not self.host.sm_exec_stalled(self.sm):
                return self.snapshot()
        raise TimeoutError("instruction still forced, check snapshot before continuing")

    def run_until(self, addr, timeout=1000):
        """Run to a one-shot breakpoint. On timeout stop and restore the word."""
        if not isinstance(addr, int) or not 0 <= addr < R.IMEM_WORDS:
            raise ValueError("address must be 0..31")
        if self._stopped(timeout) & _EXEC:
            raise RuntimeError("step the pending EXEC first")
        pc = self._read(R.SM_ADDR)
        if pc == addr:
            return self.snapshot()
        if self._read(R.SM_EXTCTRL) & (1 << R.EXTCTRL_WDT_EN_LSB):
            raise RuntimeError("watchdog can escape the breakpoint")
        side = self._read(R.SM_PINCTRL) >> R.PINCTRL_SIDESET_COUNT_LSB
        if side and not self._read(R.SM_EXECCTRL) & (1 << R.EXECCTRL_SIDE_EN_LSB):
            raise RuntimeError("mandatory side-set would write pins during the wait")

        # IMEM has no read port. Fetch the original, then put the PC back.
        try:
            self._jump(addr)
            original = self._read(R.SM_INSTR)
        finally:
            self._jump(pc)

        pointer = self.bus.read(R.IMEM_PTR)
        try:
            self.host.load_program([_WAIT], self.sm, addr)
            self.resume()
            for _ in range(timeout):
                if self._read(R.SM_ADDR) == addr:
                    # MOV/OUT EXEC may have advanced PC with a jump still
                    # pending. Confirm the fetch after stopping.
                    self._enable(False)
                    if self._read(R.SM_ADDR) == addr and not self._read(R.SM_DBG_STATE) & _EXEC:
                        break
                    self.resume()
            else:
                raise TimeoutError("breakpoint not reached")
        finally:
            self._enable(False)
            try:
                self.host.load_program([original], self.sm, addr)
            finally:
                self.bus.write(R.IMEM_PTR, pointer)
        return self.snapshot()
