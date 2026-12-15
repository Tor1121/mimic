"""I2C master: host driver for pico-examples' i2c.pio, run unmodified.

This is pio_i2c.c from pico-examples (BSD-3-Clause, Raspberry Pi Ltd) ported
line for line, plus one thing the chip adds: the stall watchdog. On an RP2040
a slave that holds SCL low forever hangs the state machine until the CPU
notices. Here the watchdog vectors the machine to the program's own error
instruction (`irq wait 0 rel`), so a dead bus looks to the driver exactly like
a NAK and the same recovery code handles both.
"""
import math

from .. import isa
from .. import regs as R
from ..host import SMConfig

ICOUNT_LSB, FINAL_LSB, DATA_LSB, NAK_LSB = 10, 9, 1, 0
SC0_SD0, SC0_SD1, SC1_SD0, SC1_SD1 = range(4)      # order of set_scl_sda's instructions


# Standard-mode I2C (up to 100 kHz) asks for these times, in nanoseconds, and
# the program gives each of them this many ticks at the least when the
# driver is in standard mode (sw/tests/test_i2c.py measures every one):
#   a START held before the clock falls        4,000   20 ticks
#   the clock high before a repeated START     4,700   20
#   the clock high before a STOP               4,000   20
#   the bus free between a STOP and a START    4,700   20 or more
#   the clock low                              4,700   15 (between two bytes)
#   the clock high                             4,000   16
STANDARD_TICK_NS = 4700 / 15           # so the shortest low of 15 ticks is long enough


class I2CMaster:
    def __init__(self, host, sm, i2c_prog, set_scl_sda_prog, pin_sda, clkdiv=1,
                 watchdog_log2=None, standard_mode=False):
        """`i2c_prog` and `set_scl_sda_prog` are the two programs of i2c.pio,
        assembled. SCL is the pin after SDA. One bit takes 32 ticks.

        `watchdog_log2`: give up on a stretched clock after 2**N ticks.

        `standard_mode`: hold START, repeated START and STOP twice as long.
        Raspberry Pi's driver gives each of them 10 ticks, 3.125 us at 100
        kHz, where standard-mode I2C asks for 4.0 and 4.7. The program is the
        same; the driver sends the instruction that sets the lines a second
        time, which changes nothing on the bus and takes ten more ticks.
        With a tick of at least 313.4 ns (`standard_clkdiv`), every
        standard-mode time is then met."""
        self.standard = standard_mode
        self.host, self.bus, self.sm = host, host.bus, sm
        self.seq = set_scl_sda_prog.instructions
        self.entry = i2c_prog.public["entry_point"]
        pin_scl = pin_sda + 1
        both = (1 << pin_sda) | (1 << pin_scl)

        host.load_program(i2c_prog, sm)
        c = SMConfig.for_program(i2c_prog)
        c.set_out_pins(pin_sda, 1).set_set_pins(pin_sda, 1).set_in_pins(pin_sda)
        c.set_sideset_pins(pin_scl).set_jmp_pin(pin_sda)
        c.set_out_shift(False, True, 16).set_in_shift(False, True, 8)
        c.set_clkdiv(clkdiv)
        c.set_host_width(16)                       # the driver writes 16-bit words
        if watchdog_log2 is not None:
            # address 1 of the program is `irq wait 0 rel`, its error exit
            c.set_watchdog(i2c_prog.labels["do_nack"] + 1, watchdog_log2)
        self.shiftctrl = c.shiftctrl

        # Open drain: the pad drives low when the program's direction bit is 0
        # and floats when it is 1. On an RP2040 this is gpio_set_oeover(INVERT).
        host.sm_init(sm, c, initial_pc=self.entry)
        # Clear both data latches before enabling either pad.
        host.sm_set_pins(sm, 0, both)
        host.sm_set_pindirs(sm, both, both)
        self.bus.write(R.PAD_OE_INV, self.bus.read(R.PAD_OE_INV) | both)
        self.bus.write(R.IRQ, 1 << sm)
        host.set_enabled(1 << sm)

    # ---- pio_i2c.c ---------------------------------------------------------
    def check_error(self):
        return bool(self.bus.read(R.IRQ) >> self.sm & 1)

    def resume_after_error(self):
        while not self.host.tx_empty(self.sm):                 # pio_sm_drain_tx_fifo()
            self.host.sm_exec(self.sm, isa.encode_out(isa.OUT_NULL, 32))
        self.host.sm_exec(self.sm, isa.encode_jmp(isa.JMP_ALWAYS, self.entry))
        self.bus.write(R.IRQ, 1 << self.sm)

    def rx_enable(self, enable):
        bit = 1 << R.SHIFTCTRL_AUTOPUSH_LSB
        self.shiftctrl = self.shiftctrl | bit if enable else self.shiftctrl & ~bit
        self.bus.write(R.sm_reg(self.sm, R.SM_SHIFTCTRL), self.shiftctrl)

    def put16(self, data):
        while self.host.tx_full(self.sm):
            pass
        self.host.put(self.sm, data)

    def put_or_err(self, data):
        while self.host.tx_full(self.sm):
            if self.check_error():
                return
        if self.check_error():
            return
        self.host.put(self.sm, data)

    def get(self):
        return self.host.get(self.sm) & 0xFF

    @staticmethod
    def standard_clkdiv(clk_hz):
        """The smallest whole divider at which standard mode's times are met:
        13 at 40 MHz, which is 96.2 kHz. (A whole divider, so that every tick
        is the same length.)"""
        return max(1, math.ceil(clk_hz * STANDARD_TICK_NS / 1e9))

    def _exec(self, words):
        """Run these words as instructions, one after another (the program's
        escape: a count, then the instructions)."""
        self.put_or_err((len(words) - 1) << ICOUNT_LSB)
        for w in words:
            self.put_or_err(w)

    def _states(self, *states):
        """The instructions that set the two lines to each state in turn; in
        standard mode a state marked with True is held for a second ten
        ticks."""
        out = []
        for st in states:
            st, long = st if isinstance(st, tuple) else (st, False)
            out += [self.seq[st]] * (2 if long and self.standard else 1)
        return out

    def start(self):
        # idle bus: pull SDA low, then the clock
        self._exec(self._states((SC1_SD0, True), SC0_SD0)
                   + [isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_NULL)])

    def stop(self):
        # clock up with SDA low, then SDA up; and the bus left free a while
        self._exec(self._states(SC0_SD0, (SC1_SD0, True), (SC1_SD1, True)))

    def repstart(self):
        self._exec(self._states(SC0_SD1, (SC1_SD1, True), (SC1_SD0, True), SC0_SD0)
                   + [isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_NULL)])

    def wait_idle(self, timeout=1_000_000):
        stalled = 1 << (R.FDEBUG_TXSTALL_LSB + self.sm)
        self.bus.write(R.FDEBUG, stalled)
        for _ in range(timeout):
            if self.bus.read(R.FDEBUG) & stalled or self.check_error():
                return
        raise TimeoutError("I2C state machine neither went idle nor reported an error")

    def _finish(self):
        self.stop()
        self.wait_idle()
        if self.check_error():
            self.resume_after_error()
            self.stop()
            return -1
        return 0

    def write_blocking(self, addr, data):
        """Returns 0, or -1 if the slave did not acknowledge (or the bus hung)."""
        data = list(data)
        self.start()
        self.rx_enable(False)
        self.put16((addr << 2) | 1)
        while data and not self.check_error():
            if not self.host.tx_full(self.sm):
                byte = data.pop(0)
                self.put_or_err((byte << DATA_LSB) | ((not data) << FINAL_LSB) | 1)
        return self._finish()

    def write_read_blocking(self, addr, data, count):
        """Write `data`, then read `count` bytes after a repeated START, with
        no STOP between (the usual way to read a device's register). Returns
        the bytes read, or None on error."""
        data = list(data)
        self.start()
        self.rx_enable(False)
        self.put16((addr << 2) | 1)
        while data and not self.check_error():
            if not self.host.tx_full(self.sm):
                self.put_or_err((data.pop(0) << DATA_LSB) | 1)
        if self.check_error():
            self._finish()
            return None
        return self.read_blocking(addr, count, restart=True)

    def read_blocking(self, addr, count, restart=False):
        """Returns the bytes read, or None on error."""
        out = []
        if restart:
            self.repstart()
        else:
            self.start()
        self.rx_enable(True)
        while not self.host.rx_empty(self.sm):
            self.get()
        self.put16((addr << 2) | 3)
        tx_remain, first = count, True
        while (tx_remain or len(out) < count) and not self.check_error():
            if tx_remain and not self.host.tx_full(self.sm):
                tx_remain -= 1
                self.put16((0xFF << 1) | (0 if tx_remain else (1 << FINAL_LSB) | (1 << NAK_LSB)))
            if not self.host.rx_empty(self.sm):
                if first:
                    self.get()                     # the address byte, read back
                    first = False
                else:
                    out.append(self.get())
        return out if self._finish() == 0 else None
