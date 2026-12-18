"""Classical CAN error signalling, with host-side fault confinement.

Merge can_extended.pio and can_errors.pio. Service poll() regularly
during traffic. After a stuff flag, leave eight idle bits for resync
following service. The machines meet the flag deadline without a host.
The host accounts for the event,
discards partial words and arms the next frame. One send at a time,
optionally retrying a missing ACK while error-active. See docs/protocols.md for the limits of this profile.
"""
from .. import isa, regs as R
from ..host import SMConfig
from .can import CanTx, setup_units
from .can_extended import ExtendedNode


class ErrorNode(ExtendedNode):
    def __init__(self, host, progs, txd, rxd, clk_hz=24e6, bitrate=500e3):
        self.host, self.progs = host, progs
        self.txd, self.rxd = txd, rxd
        self.div = clk_hz / (8 * bitrate)
        if self.div < 4 or self.div % 2:
            raise ValueError("use a multiple of 16 clocks per bit, at least 32")
        self.errors, self.acked = [], []
        self.lost = self.bad = self.own = 0
        self._start()

    def _start(self):
        host, p, div = self.host, self.progs, self.div
        self.tec = self.rec = 0
        self._words, self._pending = [], []
        self.busy = False
        host.set_enabled(15, False)
        host.bus.write(R.IRQ, 255)
        host.sm_set_pindirs(0, 0, 1 << self.txd)
        host.sm_set_pins(0, 0, 1 << self.txd)
        setup_units(host)
        self._setup_rx(p, div)

        def config(sm, name):
            host.load_program(p[name], sm)
            c = SMConfig.for_program(p[name])
            c.set_set_pins(self.txd, 1).set_out_pins(self.txd, 1)
            return c.set_in_pins(self.rxd).set_jmp_pin(self.rxd).set_clkdiv(div)

        self._tx = config(0, "can_checked_tx").set_in_pins(self.txd).set_coder()
        self._tx.set_out_shift(False, True, 32).set_in_shift(False, False, 32)
        host.sm_init(0, self._tx)
        raw = config(2, "can_runs").set_edgesync().set_mov_status(False, 0).set_status_irq(4)
        raw.set_watchdog(p["can_runs"].public["idle"], 6).set_out_shift(True, False, 32)
        host.sm_init(2, raw)
        end = config(3, "can_finish").set_in_pins(R.VPIN_CRC_OK).set_clkdiv(div / 2)
        end.set_mov_status(False, 0).set_status_irq(5).set_out_shift(True, False, 32)
        end.set_in_shift(False, True, 32)
        host.sm_init(3, end)
        self._direction()
        host.enable_in_sync(15)

    @property
    def state(self):
        if self.tec >= 256:
            return "bus-off"
        return "passive" if max(self.tec, self.rec) >= 128 else "active"

    def _direction(self):
        # The two error senders keep this bit across frames.
        level = int(self.state == "active")
        self.host.sm_exec(3, isa.encode_set(isa.SET_Y, level))
        self.host.sm_exec(2, isa.encode_set(isa.SET_Y, level))
        self.host.sm_exec(2, isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_Y))

    def send(self, ident, data=b"", rtr=False, extended=False, retries=0):
        """Retry up to retries times on an active missing ACK via poll().
        Arbitration loss and other errors still return control to the caller.
        """
        if not isinstance(retries, int) or retries < 0:
            raise ValueError("expected a nonnegative retry count")
        if self.state == "bus-off" or self.busy:
            raise RuntimeError("CAN transmitter unavailable")
        if rtr and data:
            raise ValueError("only DLC zero remote frames are supported")
        self._frame = CanTx.words(ident, data, rtr, extended)
        self._retries = retries
        self._transmit()

    def _transmit(self):
        for word in self._frame:
            self.host.put(0, word)
        self.host.bus.write(R.IRQ_FORCE, 1 << 7)
        self.busy = True

    def _account(self, error, ours):
        # ISO 11898-1 fault confinement, ordinary single-flag cases.
        before = self.state
        if error:
            self.errors.append(error)
            if self.host.bus.read(R.IRQ) & 8:
                self.host.bus.write(R.IRQ, 8)
                if not ours:
                    self.rec += 8  # first bit after our flag was dominant
        if ours:
            self.busy = False
            self.acked.append(not error)
            self.host.bus.write(R.IRQ, 1 << 6)
            samples = self.host.get(0) if not self.host.rx_empty(0) else 0
            # A passive missing-ACK flag costs nothing only when the
            # entire flag was recessive (TX saw six high RXD samples).
            quiet = bool(samples & 1)
            if not error:
                self.tec = max(0, self.tec - 1)
            elif not (error == "ack" and before == "passive" and quiet):
                self.tec += 8
        elif error:
            self.rec += 1
        else:
            self.rec = 120 if self.rec > 127 else max(0, self.rec - 1)
        if self.state == "bus-off":
            self.host.set_enabled(15, False)
            self.host.sm_set_pindirs(0, 0, 1 << self.txd)
            p = self.progs["can_recover"]
            self.host.load_program(p, 2)
            self.host.sm_init(2, SMConfig.for_program(p).set_clkdiv(self.div).set_jmp_pin(self.rxd))
            self.host.put(2, 127)
            self.host.sm_exec(2, isa.encode_pull())
            self.host.sm_exec(2, isa.encode_mov(isa.MOVD_Y, 0, isa.SRC_OSR))
            self.host.set_enabled(4)
        elif self.state != before:
            self._direction()
        elif ours and error == "ack" and self.state == "active" and self._retries:
            self._retries -= 1
            self._transmit()

    def poll(self):
        host = self.host
        flags = host.bus.read(R.IRQ)
        if self.state == "bus-off":
            if flags & 8:
                self._start()
            return []
        if flags & 4:                       # lost arbitration, no TEC penalty
            self.lost += 1
            self.busy = False
            host.sm_init(0, self._tx)
            host.bus.write(R.IRQ, 4)
            host.set_enabled(1)
        if flags & 2:                       # stuff error can truncate any field
            host.sm_init(1, self._rx_config)
            host.sm_exec(1, isa.NOP | (16 << 8))  # optional side 0 resets CRC
            host.sm_exec(1, isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_NULL))
            host.bus.write(R.IRQ, 0x33)
            host.set_enabled(2)
            self._pending.clear()
            self._words.clear()
            self._account("stuff", bool(flags & 64))
            return []
        self._pending.extend(self._receive())
        if host.rx_empty(3):
            return []
        error = (None, "form", "crc", "ack")[host.get(3)]
        self._account(error, bool(flags & 64))
        result, self._pending = self._pending, []
        return [] if error else result
