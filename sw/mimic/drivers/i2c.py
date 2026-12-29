# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2021 Raspberry Pi (Trading) Ltd. (pio_i2c.c, of which the original path is a port)
#
# Redistribution and use in source and binary forms, with or without modification, are permitted provided that the
# following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following
#    disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following
#    disclaimer in the documentation and/or other materials provided with the distribution.
#
# 3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products
#    derived from this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES,
# INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
# SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
# SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY,
# WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF
# THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
"""I2C master: host driver for pico-examples' i2c.pio, run unmodified.
I2C48 and I2C40 use local programs for exact 100 and 400 kHz.

The original path follows pio_i2c.c from pico-examples (BSD-3-Clause,
Raspberry Pi Ltd) and adds a stall watchdog. On an RP2040
a slave that holds SCL low forever hangs the state machine until the CPU
notices. Here the watchdog vectors the machine to the program's own error
instruction (`irq wait 0 rel`), so a dead bus looks to the driver exactly like
a NAK and the same recovery code handles both.
"""
import math

from .. import isa
from .. import regs as R
from ..host import SMConfig, _check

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


def _transfer(addr, count=0, data=()):
    _check(addr, 127, "I2C address")
    if not isinstance(count, int) or count < 0:
        raise ValueError("I2C read count must be a nonnegative integer")
    for byte in data:
        _check(byte, 255, "I2C data byte")


class I2CMaster:
    _sink_bits = 0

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

        host.load_program(self._words(i2c_prog), sm)
        c = SMConfig.for_program(i2c_prog)
        c.set_out_pins(pin_sda, 1).set_set_pins(pin_sda, 1).set_in_pins(pin_sda)
        c.set_sideset_pins(pin_scl).set_jmp_pin(pin_sda)
        c.set_out_shift(False, True, 16).set_in_shift(False, True, 8)
        c.set_clkdiv(clkdiv)
        c.set_host_width(16)                       # the driver writes 16-bit words
        if watchdog_log2 is not None:
            # address 1 of the program is `irq wait 0 rel`, its error exit
            vector = i2c_prog.public.get("error")
            if vector is None:
                vector = i2c_prog.labels["do_nack"] + 1
            c.set_watchdog(vector, watchdog_log2)
        self.shiftctrl = c.shiftctrl

        host.sm_init(sm, c, initial_pc=self.entry)
        if self._sink_bits:
            host.sm_set_pindirs(sm, 0, both)
        else:
            # The official program needs inverted enables.
            host.sm_set_pins(sm, both, both)
            host.sm_set_pindirs(sm, both, both)
            self.bus.write(R.PAD_OE_INV, self.bus.read(R.PAD_OE_INV) | both)
        host.sm_set_pins(sm, 0, both)
        self.bus.write(R.IRQ, 1 << sm)
        host.set_enabled(1 << sm)

    def _words(self, prog):
        return prog.instructions

    def _byte(self, data, nak=True, final=False):
        return ((int(final) << FINAL_LSB) | (data << DATA_LSB) | (int(nak) << NAK_LSB)) ^ self._sink_bits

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
        _check(data, 65535, "I2C FIFO word")
        while self.host.tx_full(self.sm):
            pass
        self.host.put(self.sm, data)

    def put_or_err(self, data):
        _check(data, 65535, "I2C FIFO word")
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
        _transfer(addr, data=data)
        self.start()
        self.rx_enable(False)
        self.put16(self._byte(addr << 1))
        while data and not self.check_error():
            if not self.host.tx_full(self.sm):
                byte = data.pop(0)
                # Only the controller's own NACK on the last read is expected.
                self.put_or_err(self._byte(byte))
        return self._finish()

    def write_read_blocking(self, addr, data, count):
        """Write `data`, then read `count` bytes after a repeated START, with
        no STOP between (the usual way to read a device's register). Returns
        the bytes read, or None on error."""
        data = list(data)
        _transfer(addr, count, data)
        self.start()
        self.rx_enable(False)
        self.put16(self._byte(addr << 1))
        while data and not self.check_error():
            if not self.host.tx_full(self.sm):
                self.put_or_err(self._byte(data.pop(0)))
        if self.check_error():
            self._finish()
            return None
        return self.read_blocking(addr, count, restart=True)

    def read_blocking(self, addr, count, restart=False):
        """Returns the bytes read, or None on error."""
        _transfer(addr, count)
        out = []
        if restart:
            self.repstart()
        else:
            self.start()
        self.rx_enable(True)
        while not self.host.rx_empty(self.sm):
            self.get()
        self.put16(self._byte(addr << 1 | 1))
        tx_remain, first = count, True
        while (tx_remain or len(out) < count) and not self.check_error():
            if tx_remain and not self.host.tx_full(self.sm):
                tx_remain -= 1
                self.put16(self._byte(0xFF, nak=not tx_remain, final=not tx_remain))
            if not self.host.rx_empty(self.sm):
                if first:
                    self.get()                     # the address byte, read back
                    first = False
                else:
                    out.append(self.get())
        return out if self._finish() == 0 else None


class I2C48(I2CMaster):
    """Use the assembled i2c_48.pio programs on a 48 MHz chip, from reset.
    Single controller, external pull-ups. Standard mode selects 100 kHz,
    otherwise 400 kHz. The host can extend low time between bytes.
    """

    _fast_div, _standard_div = 5, 12
    _standard_program = "i2c_std48"
    _standard_states = (2, 3)
    _sink_bits = 0x1ff  # complement just SDA and ACK, leaving control fields alone

    def __init__(self, host, sm, progs, pin_sda, standard_mode=False, watchdog_log2=None):
        if not 0 <= pin_sda < R.N_OE - 1:
            raise ValueError("I2C needs two adjacent bidirectional pads")
        both = 3 << pin_sda
        if (host.bus.read(R.PAD_OUT_INV) | host.bus.read(R.PAD_OE_INV)) & both:
            raise ValueError("I2C needs uninverted pads")
        name = self._standard_program if standard_mode else "i2c_48"
        super().__init__(host, sm, progs[name], progs["i2c_48_states"], pin_sda,
                         self._standard_div if standard_mode else self._fast_div,
                         watchdog_log2, standard_mode)

    def _states(self, *states):
        if not self.standard:
            return super()._states(*states)
        # At 48 MHz each SET takes ten 250 ns ticks including loop overhead.
        # Allow two SETs for low and three for a released clock before
        # START or STOP, including up to one microsecond of rise time.
        words = []
        for state in states:
            level, long = state if isinstance(state, tuple) else (state, False)
            words.extend([self.seq[level]] * self._standard_states[long])
        return words

    def start(self):
        self._start([])

    def repstart(self):
        self._start(self._states(SC0_SD1, (SC1_SD1, True)))

    def _start(self, prefix):
        # Clear ISR while SCL is still high. End the escape with a
        # jump that pulls SCL down, so the address follows the same
        # five-tick path as the first bit after an ACK.
        clear = isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_NULL)
        fall = isa.encode_jmp(isa.JMP_ALWAYS, self.entry, ds=0b11000)
        self._exec(prefix + self._states((SC1_SD0, True)) + [clear, fall])

    def stop(self):
        # Allow for SDA rise time before counting the bus-free interval.
        self._exec(self._states(SC0_SD0, (SC1_SD0, True), SC1_SD1, SC1_SD1))


class I2C40(I2C48):
    """Same programs and wiring at 40 MHz. One more WAIT delay tick
    gives 25 ticks per bit. Fast is 13 low, 12 high. Standard is 12
    low, 13 high. The shortest Fast low has no extra clock.
    """

    _fast_div, _standard_div = 4, 16
    _standard_program = "i2c_48"
    _standard_states = (1, 2)

    def _words(self, prog):
        words = list(prog.instructions)
        # Add one tick to high. For Standard mode also move a tick
        # from OUT to WAIT. Leave the caller's program table unchanged.
        for label, delay in (("bitloop", 2), ("ack", 3)):
            i = prog.public[label]
            if (words[i] != isa.encode_out(isa.OUT_PINDIRS, 1, ds=7)
                    or words[i + 2] != isa.encode_wait(1, isa.WAIT_PIN, 1, ds=delay)):
                raise ValueError("expected the i2c_48 data and ACK loops")
            if self.standard:
                words[i] = isa.encode_out(isa.OUT_PINDIRS, 1, ds=6)
            words[i + 2] = isa.encode_wait(1, isa.WAIT_PIN, 1, ds=delay + 1 + self.standard)
        return words
