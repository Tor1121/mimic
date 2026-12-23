"""Share SM3 between USB control handshakes and one interrupt IN endpoint."""
from .. import isa
from .. import regs as R
from ..host import SMConfig
from ..program import Program
from .usb_device import SYNC, PID, token_word


def _program(input_base):
    from ..isa import (encode_irq, encode_wait, encode_mov, encode_set, encode_in, encode_jmp,
                       encode_out, encode_push, WAIT_PIN, WAIT_IRQ, MOVD_X, MOVD_ISR, MOVD_OSR,
                       MOV_OP_NONE, MOV_OP_INVERT, MOV_OP_REVERSE, SRC_PINS, SRC_STATUS, SRC_X,
                       SRC_ISR, SET_X, SET_PINS, SET_PINDIRS, OUT_NULL, OUT_PINS, OUT_X, OUT_ISR,
                       JMP_ALWAYS, JMP_NOT_X, JMP_X_DEC, JMP_X_NE_Y, JMP_PIN)

    # Y is a complete IN token, including SYNC, address, endpoint and
    # CRC5. After an unrelated packet the first WAIT can be a tick
    # late. Resynchronise on the second edge. Test for SE0 three ticks
    # after sampling so a slightly late end does not cost another bit.
    words = [
        encode_wait(1, WAIT_PIN, 0),                           # 0
        encode_in(SRC_PINS, 1),
        encode_wait(0, WAIT_PIN, 0, 1),
        encode_in(SRC_PINS, 1, 2),
        encode_jmp(JMP_PIN, 3),
        encode_mov(MOVD_X, MOV_OP_NONE, SRC_ISR),
        encode_jmp(JMP_X_NE_Y, 16),
        encode_mov(MOVD_X, MOV_OP_NONE, SRC_STATUS),           # IRQ5
        encode_jmp(JMP_NOT_X, 24),
        # Request store words 1017..1023. Overlap the last lookups
        # with transmission. A 16-bit autopull feeds the line coder.
        encode_set(SET_X, 6),                                  # 9
        encode_mov(MOVD_ISR, MOV_OP_INVERT, SRC_X),
        encode_push(),
        encode_jmp(JMP_X_DEC, 10),
        encode_out(OUT_X, 16),                                 # bits minus one
        encode_irq(True, False, 5),
        encode_jmp(JMP_ALWAYS, 26),
        # For any other packet, allow SM1 or SM2 to request a control
        # handshake. A watchdog returns to 0 if neither asks. Select the
        # reply by IRQ6..0 in reverse order. WAIT already cleared IRQ0.
        encode_wait(1, WAIT_IRQ, 0),                           # 16
        encode_mov(MOVD_OSR, MOV_OP_REVERSE, SRC_PINS),
        encode_out(OUT_NULL, (9 + input_base) % 32),
        encode_out(OUT_ISR, 7),
        encode_irq(True, False, 1),
        encode_push(),                                         # 21
        encode_set(SET_X, 15, 1),
        encode_jmp(JMP_ALWAYS, 26),
        encode_mov(MOVD_ISR, MOV_OP_NONE, SRC_X),              # 24 interrupt NAK, word 0
        encode_jmp(JMP_ALWAYS, 21, 2),
        encode_set(SET_PINDIRS, 3),                           # 26
        encode_out(OUT_PINS, 1, 1),
        encode_jmp(JMP_X_DEC, 27, 1),
        encode_set(SET_PINS, 0, 7),
        encode_set(SET_PINS, 2, 3),
        encode_set(SET_PINDIRS, 0),
    ]
    start = 0
    if input_base == R.VPIN_MATCH:
        # The rotated IRQ field now ends at bit 9. Discard six more
        # bits so autopull fetches the first lookup result. Put the
        # NAK path below wrap to leave room, keeping live slots 6,9..15.
        start = 2
        words[:5] = [words[24], encode_jmp(JMP_ALWAYS, 22, 2),
                     encode_wait(1, WAIT_PIN, 0), encode_in(SRC_PINS, 1, 2),
                     encode_jmp(JMP_PIN, 3)]
        words[8] = encode_jmp(JMP_NOT_X, 0)
        words[20:25] = [encode_out(OUT_NULL, 6)] + words[20:24]
    return Program("usb_hs", words, wrap_target=start, wrap=len(words) - 1)


def _crc16(data):
    # Reflected USB CRC16, low byte on the wire first.
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc ^ 0xFFFF


class InterruptIn:
    """One report slot, independent of the eight-byte control queue.

    Construct via UsbDevice(..., full_speed=True, interrupt_in=1). Once
    configured, call device.interrupt.sent() and queue exactly eight
    bytes when it returns True. The first report is DATA0. Select a PID
    explicitly to repeat one. Empty polls return NAK. This mode does not
    check the host's ACK, on either endpoint. Provide matching descriptors
    and handle class requests in the host application.

    The handshake machine uses IRQ5, the store lookup port, words 0..63
    and 1017..1023. Do not run another store user alongside it. An
    address change drops any queued report and resets the toggle.
    """

    def __init__(self, device, endpoint):
        self._dev, self.endpoint = device, endpoint
        self.program = _program(device._input)
        self._target = None
        bus = device.host.bus
        bus.write(R.STORE_PTR, 0)
        for addr in range(64):
            # IRQ1 (ACK) wins over IRQ6 (STALL), as on endpoint zero alone.
            pid = "ACK" if addr & 32 else "STALL" if addr & 1 else "NAK"
            bus.write(R.STORE_DATA, SYNC | (PID[pid] << 8))

    def _listen(self, addr):
        dev = self._dev
        host, sm, dm = dev.host, dev.HS, dev.dm
        bit = 1 << sm
        on = host._enable & bit
        if on:
            # The SETUP may still need its ACK.
            host.bus.idle(112)
        c = SMConfig.for_program(self.program)
        c.set_in_pins(dev._input).set_jmp_pin(R.VPIN_LINE).set_in_shift(True, False, 32)
        c.set_set_pins(dm, 2).set_out_pins(dm, 2).set_out_shift(True, True, 16)
        # A control NAK can take twelve clocks. A longer wait can miss
        # the first bit of the next token at minimum packet spacing.
        c.set_coder().set_mov_status(False, 0).set_status_irq(5).set_watchdog_ticks(self.program.wrap_target, 12)
        host.sm_init(sm, c, initial_pc=self.program.wrap_target)
        if self._target is not None:
            self._restore()
        host.sm_set_pindirs(sm, 0, 3 << dm)
        dev._load(sm, "y", token_word("IN", addr, self.endpoint))
        host.sm_exec(sm, isa.encode_out(isa.OUT_NULL, 32))
        host.sm_set_pins(sm, 2 << dm, 3 << dm)
        host.bus.write(R.IRQ, (1 << 5) | 3)
        host.bus.write(R.STREAM_RX, (1 << 31) | (sm << 28) | (1 << R.STREAM_LOOK_LSB))
        host.set_enabled(on)
        self._queued = False
        self._next = "DATA0"

    def _readdress(self, addr):
        # While changing address we still owe a NAK for every control
        # IN until the status packet is ready. Stopping SM3 to load Y
        # over SPI takes hundreds of bit times. Instead borrow the seven
        # instructions for a ready report. IRQ5 is down, so the report
        # path cannot run. Change only one live branch, at 6, last.
        dev = self._dev
        host, sm = dev.host, dev.HS
        if self._queued:
            self.reset()
            host.bus.idle(500)   # let any report in progress finish
        self._target = token_word("IN", addr, self.endpoint)
        host.bus.write(R.STORE_PTR, 1023)
        host.bus.write(R.STORE_DATA, self._target >> 16)
        # On an unmatched token (including the host's next IN 0),
        # keep SYNC and PID from Y and fetch the new high half from
        # word 1023. Fall through to the usual control handshake at 16.
        host.load_program([
            isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_INVERT, isa.SRC_NULL),
            isa.encode_push(),
            isa.encode_in(isa.SRC_Y, 16),
            isa.encode_pull(),
            isa.encode_in(isa.SRC_OSR, 16),
            isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_ISR),
            isa.encode_out(isa.OUT_NULL, 16),
        ], sm, 9)
        host.load_program([isa.encode_jmp(isa.JMP_X_NE_Y, 9)], sm, 6)

    def _restore(self):
        dev = self._dev
        words = self.program.instructions
        dev.host.load_program(words[6:7], dev.HS, 6)
        dev.host.bus.idle(24)    # drain the last lookup before replacing it
        dev.host.load_program(words[9:16], dev.HS, 9)
        self._target = None

    def _finish_address(self):
        if self._target is not None:
            dev = self._dev
            if dev.host.bus.read(R.sm_reg(dev.HS, R.SM_DBG_Y)) == self._target:
                self._restore()

    def reset(self):
        """Discard a pending report and reset the toggle on reconfiguration.
        Call during a bus reset or SETUP, with no report in flight.
        """
        self._dev.host.bus.write(R.IRQ, 1 << 5)
        self._queued = False
        self._next = "DATA0"

    def sent(self):
        """True once the report has left the wire, or if nothing was queued."""
        if self._target is not None:
            self._finish_address()
            if self._target is not None:
                return False
        if not self._queued:
            return True
        host = self._dev.host
        if host.bus.read(R.IRQ) & (1 << 5):
            return False
        # The flag fell after the seventh request. Wait until it is
        # safe to overwrite the memory occupied by the report.
        pc = host.bus.read(R.sm_reg(self._dev.HS, R.SM_ADDR))
        if 9 <= pc <= 15 or pc >= 26:
            return False
        self._queued = False
        return True

    def queue(self, data, pid=None):
        """Queue one report, leaving responses to endpoint zero untouched."""
        if pid is None:
            pid = self._next
        if len(data) != 8 or pid not in ("DATA0", "DATA1"):
            raise ValueError("expected eight bytes and a data PID")
        if not self.sent():
            raise ValueError("report pending")
        data = bytes(data)
        bus = self._dev.host.bus
        words = [95, SYNC | (PID[pid] << 8)]
        words.extend(data[i] | data[i + 1] << 8 for i in range(0, 8, 2))
        words.append(_crc16(data))
        bus.write(R.STORE_PTR, 1017)
        for word in words:
            # The host write and its read-ahead take two store clocks.
            # Leave a slot for a control handshake between writes, even
            # on a host bus much faster than SPI.
            bus.idle(2)
            bus.write(R.STORE_DATA, word)
        # Publish only after the complete packet and its CRC are in RAM.
        bus.write(R.IRQ_FORCE, 1 << 5)
        self._queued = True
        self._next = "DATA1" if pid == "DATA0" else "DATA0"
