"""CAN with 11-bit or 29-bit identifiers. The default programs in
sw/examples/can.pio use three machines. A mixed node adds a fourth
machine for the header (can_mixed.py). Both versions need
the line coder's LEVELS setting, in the chip since December 6, 2026
(docs/can-notes.md)."""
from .. import isa
from .. import regs as R
from ..host import SMConfig

POLY = 0x4599                       # CRC-15
RESIDUE = 0x4599                    # the register after a good frame's CRC and one recessive bit
READY, OURS, LOST = 7, 6, 5         # IRQ flags (can.pio has the list)


def crc15(bits):
    reg = 0
    for b in bits:
        top = (reg >> 14) & 1
        reg = (reg << 1) & 0x7FFF
        if top ^ b:
            reg ^= POLY
    return reg


def setup_units(host):
    """The two shared units as CAN wants them. Line coder: stuffing on
    levels after five equal bits; idle level 0, because the programs deal
    with the start bit themselves and the coder comes in after it. CRC
    unit: CRC-15 from zero. The receiver passes the bit after the CRC
    through the unit as well, so that "good" means a right CRC and a
    recessive delimiter: a bus stuck low reads as a frame of zeros with a
    right CRC otherwise."""
    host.coder_config(nrzi=False, stuff=4, idle=0, levels=True)
    host.crc_config(0, 15, POLY, residue=RESIDUE)
    host.crc_config(1, 15, POLY, residue=RESIDUE)


class CanTx:
    """Transmitter and arbiter. send() queues a frame; poll(), called now
    and then, moves frames into the chip one at a time, sends again what
    lost the bus to another node, and notes in `acked` whether each frame
    that went out was acknowledged."""

    def __init__(self, host, sm, arb_sm, progs, txd, rxd, clk_hz=24e6, bitrate=500e3):
        assert rxd == txd + 1, "the arbiter reads TXD and RXD as two neighbouring pins"
        self.host, self.sm = host, sm
        self.acked, self.lost = [], 0               # per frame sent; times a frame lost the bus
        self._queue, self._flying = [], None
        setup_units(host)
        host.load_program(progs["can_tx"], sm)
        c = SMConfig.for_program(progs["can_tx"])
        c.set_out_pins(txd, 1).set_set_pins(txd, 1).set_in_pins(rxd).set_jmp_pin(rxd)
        c.set_out_shift(False, True, 32).set_in_shift(False, False, 32)
        c.set_clkdiv(clk_hz / (8 * bitrate)).set_coder()
        self._cfg = c
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, 1 << txd, dirs=True)      # TXD released ...
        host.sm_set_pins(sm, 0, 1 << txd)                 # ... with a 0 in its latch
        host.load_program(progs["can_arb"], arb_sm)
        a = SMConfig.for_program(progs["can_arb"])
        a.set_in_pins(txd).set_set_pins(txd, 1).set_in_shift(False, False, 32).set_clkdiv(1)
        host.sm_init(arb_sm, a)
        host.bus.write(R.IRQ, (1 << READY) | (1 << OURS) | (1 << LOST) | (1 << 4))
        host.set_enabled((1 << sm) | (1 << arb_sm))

    @staticmethod
    def words(ident, data=b"", rtr=False, extended=False):
        """A frame as the transmitter wants it: the count, then the bits
        from the identifier to the end of the CRC, in words of 32."""
        assert 0 <= ident < (1 << (29 if extended else 11)) and len(data) <= 8
        bits = [(ident >> k) & 1 for k in range(28 if extended else 10, -1, -1)]
        if extended:
            bits[11:11] = [1, 1]                  # SRR and IDE after the base identifier
        bits += [int(rtr), 0, 0]                  # RTR, IDE/r1, r0
        bits += [(len(data) >> (3 - k)) & 1 for k in range(4)]
        if not rtr:
            bits += [(byte >> (7 - k)) & 1 for byte in data for k in range(8)]
        crc = crc15(bits)                                 # the start bit, a 0, leaves a CRC from zero as it is
        bits += [(crc >> (14 - k)) & 1 for k in range(15)]
        bits = [((len(bits) - 1) >> (7 - k)) & 1 for k in range(8)] + bits
        bits += [0] * (-len(bits) % 32)
        return [sum(b << (31 - k) for k, b in enumerate(bits[i:i + 32])) for i in range(0, len(bits), 32)]

    def send(self, ident, data=b"", rtr=False, extended=False):
        """Queue up to eight bytes. Pass extended=True even for a 29-bit ID
        whose value fits in eleven bits. The longest frame takes 125 bits
        including the count, so still fits in four FIFO entries."""
        self._queue.append(self.words(ident, data, rtr, extended))

    def poll(self):
        host = self.host
        if self._flying is not None and (host.bus.read(R.IRQ) >> LOST) & 1:
            # another node won the bus: the machine has stopped in the middle
            # of the frame. Start it afresh; the frame goes to the head of the queue
            host.sm_init(self.sm, self._cfg)
            host.bus.write(R.IRQ, 1 << LOST)
            host.set_enabled(1 << self.sm)
            self._queue.insert(0, self._flying)
            self._flying = None
            self.lost += 1
        while not host.rx_empty(self.sm):
            self.acked.append(host.get(self.sm) & 1 == 0)
            self._flying = None
        if self._flying is None and self._queue:
            self._flying = self._queue.pop(0)
            for w in self._flying:                        # four words at most: the FIFO holds them all
                host.put(self.sm, w)
            host.bus.write(R.IRQ_FORCE, 1 << READY)       # and only now may the machine begin

    def idle(self):
        """Nothing queued and nothing on its way."""
        return self._flying is None and not self._queue


class CanRx:
    """The receiver: follows every frame on the bus and acknowledges the
    good ones that are not our own. frames() gives what has come in."""

    def __init__(self, host, sm, prog, txd, rxd, clk_hz=24e6, bitrate=500e3, mixed=None):
        """With the two programs from can_mixed.programs() as mixed, use
        machine sm-1 as well. This mode reports the IDE bit with each
        frame. Even the longest frames fit the four-word FIFO."""
        self.mixed = mixed is not None
        if self.mixed:
            if not 0 <= txd < R.N_OE:
                raise ValueError("TXD needs a bidirectional pad for ACK")
            if sm < 1:
                raise ValueError("a mixed receiver needs the machine before it")
            prog = mixed["can_mixed_rx"]
        self.host, self.sm = host, sm
        self.bad, self.own = 0, 0                         # frames that were not good; our own, read back good
        self._words = []
        setup_units(host)
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(rxd).set_set_pins(txd, 1).set_jmp_pin(R.VPIN_CRC_OK)
        c.set_sideset_pins(R.VPIN_CRC_EN)
        c.set_in_shift(False, True, 32).set_out_shift(True, False, 32)
        c.set_mov_status(False, 0).set_status_irq(OURS)   # STATUS: the frame on the bus is our transmitter's
        c.set_clkdiv(clk_hz / (8 * bitrate)).set_edgesync().set_coder().set_crc()
        if self.mixed:
            f = mixed["can_format"]
            host.load_program(f, sm - 1)
            cfg = SMConfig.for_program(f).set_in_pins(rxd).set_in_shift(False, False, 32)
            cfg.set_out_shift(True, False, 32).set_clkdiv(clk_hz / (8 * bitrate))
            cfg.set_edgesync().set_coder().set_watchdog(f.public["idle"], 6)
            host.sm_init(sm - 1, cfg)
            # A count for the header loop and one instruction for OUT EXEC.
            # IDE selects one of these two words on the chip for each frame.
            host.put(sm - 1, (isa.NOP << 16) | 23)
            host.put(sm - 1, (isa.encode_push() << 16) | 3)
            host.bus.write(R.IRQ, 1 << 3)
            c.set_tx_link()
        else:
            c.set_watchdog(prog.public["idle"], 6)        # eight bit times with no edge
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, 1 << txd, dirs=True)
        host.sm_set_pins(sm, 0, 1 << txd)                 # a 0 in TXD's latch, for the ACK
        if self.mixed:
            host.enable_in_sync(3 << (sm - 1))
        else:
            host.set_enabled(1 << sm)

    def frames(self):
        """The good frames from other nodes since the last call, in order:
        (identifier, data, remote request), with a fourth field (extended)
        for the mixed receiver."""
        while not self.host.rx_empty(self.sm):
            self._words.append(self.host.get(self.sm))
        if self.mixed:
            from .can_mixed import receive
            return receive(self)
        out = []
        while self._words:
            head = self._words[0]
            length = head & 15
            nbits = 8 * length + 16                       # data, CRC and its delimiter
            n = nbits // 32 + 1
            if len(self._words) < 1 + n:
                break                                     # the rest is still to come
            body, self._words = self._words[1:1 + n], self._words[1 + n:]
            remote = bool((head >> 6) & 1)
            if body[-1] == 2:
                self.own += 1
            elif body[-1] >> 24 or (head >> 4) & 3 or length > 8 or (remote and length):
                self.bad += 1
            else:
                stream = 0
                for w in body[:-1]:
                    stream = (stream << 32) | w
                stream = (stream << (nbits % 32)) | body[-1]
                out.append(((head >> 7) & 0x7FF, (stream >> 16).to_bytes(length, "big"), remote))
        return out


class CanNode:
    """A mixed node (mixed=True) uses all four machines and flag 3 in
    addition to the resources of the standard node. Each frame fits the
    RX FIFO. Poll regularly to make room for the next one. Both modes
    support classical data frames up to eight bytes and remote requests
    with DLC zero. Neither sends error frames."""

    def __init__(self, host, progs, txd, rxd, clk_hz=24e6, bitrate=500e3, sms=None, mixed=False):
        if sms is None:
            sms = (0, 2, 3) if mixed else (0, 1, 2)
        extra = None
        if mixed:
            if len(sms) != 3 or (set(sms) | {sms[1] - 1}) != {0, 1, 2, 3}:
                raise ValueError("the machine before the receiver must be free")
            if "can_format" in progs:
                extra = progs
            else:
                from .can_mixed import programs
                extra = programs()
        self.rx = CanRx(host, sms[1], progs["can_rx"], txd, rxd, clk_hz, bitrate, extra)
        self.tx = CanTx(host, sms[0], sms[2], progs, txd, rxd, clk_hz, bitrate)

    def send(self, ident, data=b"", rtr=False, extended=False):
        if extended and not self.rx.mixed:
            raise ValueError("use mixed=True to listen to 29-bit frames")
        self.tx.send(ident, data, rtr, extended)

    def poll(self):
        """Keep the transmitter going; the frames received since the last call."""
        self.tx.poll()
        return self.rx.frames()
