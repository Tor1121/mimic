"""A low-speed USB device: host driver for sw/examples/usb_device.pio.

The four state machines answer the bus by themselves (ACK, NAK, data with
its CRC); this side only reads the requests that arrived and queues the
packets to send, as slowly as it likes."""
from .. import isa
from .. import regs as R
from ..host import SMConfig

SYNC = 0x80
PID = {"OUT": 0xE1, "IN": 0x69, "SETUP": 0x2D, "DATA0": 0xC3, "DATA1": 0x4B, "ACK": 0xD2, "NAK": 0x5A}


def crc5(value, nbits=11):
    """CRC5 of a token's address and endpoint, as the five bits on the wire
    (first bit in bit 0)."""
    reg = 0x1F
    for i in range(nbits):
        top = (reg >> 4) & 1
        reg = (reg << 1) & 0x1F
        if top ^ ((value >> i) & 1):
            reg ^= 0x05
    reg ^= 0x1F
    return sum(((reg >> (4 - i)) & 1) << i for i in range(5))


def token_word(name, addr, endp=0):
    """A whole token (sync, identifier, address, endpoint, CRC5) as it sits
    in a state machine's ISR after 32 right shifts."""
    body = (addr & 0x7F) | ((endp & 0xF) << 7)
    return SYNC | (PID[name] << 8) | (body << 16) | (crc5(body) << 27)


class UsbDevice:
    TOKEN, DATA, IN, HS = 0, 1, 2, 3          # which machine runs which program

    def __init__(self, host, progs, dp, clk_hz=24e6, addr=0):
        """progs: the four programs of usb_device.pio by name. dp: the pad of
        D+ (D- is the next one; both bidirectional). clk_hz: sixteen times
        the bit rate, 24 MHz for low speed."""
        self.host, self.dp, self.addr = host, dp, None
        div = int(round(clk_hz / 1.5e6 / 2))                      # clocks per tick, at two ticks a bit
        host.coder_config(nrzi=True, stuff=6, idle=0, pair=dp)
        host.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
        for sm, name in ((0, "usb_token"), (1, "usb_data"), (2, "usb_in"), (3, "usb_hs")):
            host.load_program(progs[name], sm)

        c = SMConfig.for_program(progs["usb_token"])
        c.set_in_pins(dp).set_jmp_pin(R.VPIN_LINE).set_in_shift(True, False, 32)
        c.set_clkdiv_int_frac(div).set_edgesync().set_coder()
        host.sm_init(self.TOKEN, c)

        p = progs["usb_data"]
        c = SMConfig.for_program(p)
        c.set_in_pins(dp).set_jmp_pin(R.VPIN_LINE).set_set_pins(R.VPIN_CRC_LSB, 3)
        c.set_in_shift(True, True, 32).set_mov_status(False, 1).set_tx_link()
        c.set_clkdiv_int_frac(div).set_edgesync().set_coder().set_crc()
        c.set_watchdog(p.public["idle"], 4)                      # sixteen ticks
        host.sm_init(self.DATA, c)

        c = SMConfig.for_program(progs["usb_in"])
        c.set_in_pins(dp).set_jmp_pin(R.VPIN_LINE).set_out_pins(dp, 2).set_set_pins(dp, 2)
        c.set_sideset_pins(R.VPIN_CRC_LSB)
        c.set_in_shift(True, False, 32).set_out_shift(True, True, 32).set_mov_status(False, 15)
        c.set_clkdiv_int_frac(div // 2).set_edgesync().set_coder().set_crc()
        self._in_cfg = c
        host.sm_init(self.IN, c)

        c = SMConfig.for_program(progs["usb_hs"])
        c.set_out_pins(dp, 2).set_set_pins(dp, 2).set_jmp_pin(R.VPIN_IRQ_LSB + 1)
        c.set_out_shift(True, False, 32).set_clkdiv_int_frac(div).set_coder()
        host.sm_init(self.HS, c)
        self._load(self.HS, "y", SYNC | (PID["ACK"] << 8) | (SYNC << 16) | (PID["NAK"] << 24))
        host.sm_set_pins(self.HS, 2 << dp, 3 << dp)               # the pair's latches: idle (D- high)

        self.set_address(addr)
        host.set_enabled(0b1111)

    def _exec(self, sm, instr):
        self.host.sm_exec(sm, instr)

    def _load(self, sm, reg, value):
        """A 32-bit constant into X or Y, through the TX FIFO."""
        self.host.put(sm, value)
        self._exec(sm, isa.encode(isa.OP_PUSHPULL, 0xA0, 0))                         # pull
        self._exec(sm, isa.encode(isa.OP_MOV, ((1 if reg == "x" else 2) << 5) | 7, 0))   # mov x/y, osr

    def set_address(self, addr):
        """The address the device answers to (0 after a bus reset, then what
        SET_ADDRESS said, once that request's status stage is over)."""
        self._load(self.TOKEN, "y", token_word("SETUP", addr))
        self.host.put(self.TOKEN, token_word("OUT", addr))
        self._exec(self.TOKEN, isa.encode(isa.OP_PUSHPULL, 0xA0, 0))                 # pull: stays in the OSR
        self._load(self.IN, "y", token_word("IN", addr))
        self._exec(self.IN, isa.encode(isa.OP_OUT, (3 << 5) | 0, 0))                 # out null, 32: OSR empty again
        self.addr = addr

    def queue(self, name, payload=b""):
        """Queue one data packet ("DATA0" or "DATA1", up to eight bytes) as
        the answer to the next IN. Until it is all in the FIFO the device
        answers NAK; the CRC is appended by the chip."""
        bits = len(payload) * 8
        words = []
        for i in range(0, len(payload), 4):
            chunk = payload[i:i + 4]
            words.append(sum(b << (8 * k) for k, b in enumerate(chunk)))
        # STATUS_N: the number of words that follow the first, so that a
        # packet half written is not taken for a whole one
        self._in_cfg.set_mov_status(False, len(words))
        self.host.bus.write(R.sm_reg(self.IN, R.SM_EXECCTRL), self._in_cfg.execctrl)
        head = SYNC | (PID[name] << 8) | ((bits - 2 if bits else 0) << 16)
        for w in [head] + words:
            self.host.put(self.IN, w)

    def sent(self):
        """True when the queued packet has gone out."""
        return self.host.tx_empty(self.IN) and self.host.bus.read(R.sm_reg(self.IN, R.SM_ADDR)) < 10

    def request(self):
        """What arrived for this device since the last call: None, or
        ("SETUP", eight bytes) or ("OUT", b"") (the status stage of a
        request). Words of packets whose CRC was wrong are dropped."""
        words = []
        while not self.host.rx_empty(self.DATA):
            words.append(self.host.get(self.DATA))
        self._pending = getattr(self, "_pending", []) + words
        for kind, n in (("SETUP", 3), ("OUT", 1)):
            tok = token_word(kind, self.addr)
            if tok in self._pending:
                i = self._pending.index(tok)
                data, self._pending = self._pending[max(0, i - n):i], self._pending[i + 1:]
                if len(data) < n:
                    return None
                raw = b"".join(bytes((w >> s) & 0xFF for s in (0, 8, 16, 24)) for w in data)
                return kind, raw[2:-2]                          # without sync, identifier and CRC
        return None
