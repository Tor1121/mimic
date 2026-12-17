"""10BASE-T Ethernet: host drivers for sw/examples/ethernet_tx.pio and
the two receive programs. `EthernetTx` sends frames of up to 144 bytes at
20 MHz. At 40 MHz, `Ethernet` receives up to 100 bytes before the FCS in
the FIFO chain, and `StoreEthernet` up to 1,518 bytes including the FCS
in the store. First the sending:

The four machines' FIFOs are one queue (FIFO links); the host fills it with
a frame at its own pace, raises a flag, and machine 3 sends the frame in one
burst: Manchester from the line coder, the frame check sequence from the CRC
unit. In between it sends link pulses, so that the port at the other end of
the cable keeps its link up. The chip's clock must be 20 MHz: a bit is two
clocks."""
from .. import isa
from .. import regs as R
from ..host import SMConfig

PREAMBLE = (0x55555555, 0xD5555555)      # seven bytes 0x55 and the start-of-frame 0xD5, low bit first


def frame_words(frame):
    """What machine 3 wants in its queue for a frame: the two counts, the
    preamble, the frame."""
    data = frame + bytes(-len(frame) % 4)
    words = [62 | ((len(frame) * 8 - 2) << 16)] + list(PREAMBLE)         # (no * in a list: MicroPython)
    return words + [int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data), 4)]


class EthernetTx:
    GO = 4                               # IRQ flag: a whole frame is queued
    MIN, MAX = 60, 144                   # bytes of a frame without its CRC: the standard's least, the queue's most

    def __init__(self, host, progs, td, pulse_log2=18):
        """progs: the assembled ethernet_tx.pio. td: the pad of TD+; TD- is
        the next one. pulse_log2: a link pulse after 2**pulse_log2 clocks
        without a frame (18: 13 ms at 20 MHz; the standard wants 8 to 24
        ms); None for no link pulses."""
        self.host = host
        for sm in (0, 1, 2):
            host.load_program(progs["relay"], sm)
            c = SMConfig.for_program(progs["relay"])
            c.set_clkdiv_int_frac(1).set_out_shift(True, True, 32)
            if sm:
                c.set_tx_link()
            host.sm_init(sm, c)
        p = progs["ethernet_tx"]
        host.load_program(p, 3)
        c = SMConfig.for_program(p)
        c.set_out_pins(td, 2).set_set_pins(td, 2).set_sideset_pins(R.VPIN_CRC_LSB)
        c.set_out_shift(True, True, 32).set_fifo_join("tx").set_clkdiv_int_frac(1)
        c.set_tx_link().set_coder().set_crc()
        if pulse_log2 is not None:
            c.set_watchdog(p.public["beat"], pulse_log2)     # the wait for a frame is the stall it watches
        host.sm_init(3, c)
        for which in (0, 1):             # CRC-32 as Ethernet uses it; both sets, they share a register
            host.crc_config(which, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True, send_inverted=True)
        host.coder_config(nrzi=False, stuff=0, idle=0, manchester=True)
        host.set_enabled(0b1111)

    def send(self, frame):
        """Queue one frame (destination address first, no CRC) and start
        it. Shorter than the standard's 60 bytes: padded with zeros."""
        frame = bytes(frame) + bytes(max(0, self.MIN - len(frame)))
        if len(frame) > self.MAX:
            raise ValueError("a frame of %d bytes does not fit the queue (%d)" % (len(frame), self.MAX))
        for w in frame_words(frame):
            while self.host.tx_full(0):
                pass
            self.host.put(0, w)
        self.host.bus.write(R.IRQ_FORCE, 1 << self.GO)
        return frame


class Ethernet:
    """10BASE-T Ethernet both ways, one frame at a time. The chip's clock
    must be 40 MHz: the Manchester receiver takes eight samples of a bit,
    two a clock.

    Machine 0 takes the bits of an arriving frame from the receiver while
    the CRC unit checks them; machine 3 sends, and in the quiet sends link
    pulses, without which the port at the other end of the cable would take
    the link for dead and send us nothing. Machines 1 and 2 are the queue in
    between, for both directions in turn: the frame that arrived waits there
    for the host, and the frame to send waits there for machine 3.

        eth.listen()                    take the next frame that arrives
        eth.poll()                      None, or (frame, good)
        eth.send(frame)                 send one; then listen() may follow at once
        eth.sent()                      True when it has gone, all of it
    """
    GO, NEXT = 4, 5                      # IRQ flags: "a frame is queued" (machine 3), "the next frame, please" (machine 0)
    TX_PROGRAM = "ethernet_tx"
    HOST_FCS = False
    RX_PROGRAM = "ethernet_rx"
    PUSH_BITS = 32
    STORE_RX = False
    ROOM = 26 * 32                       # bits of a frame the queue holds (`set x, 26` in ethernet_rx.pio)
    RX_MAX = ROOM // 8 - 4               # so the longest frame received, without its CRC, in bytes
    TX_MIN, TX_MAX = 60, 104             # and sent: the standard's least, the queue's most

    def __init__(self, host, tx_progs, rx_progs, td, rd, pulse_log2=18):
        """tx_progs, rx_progs: the assembled ethernet_tx.pio and
        the receive program named by RX_PROGRAM. td: the pad of TD+.
        TD- is the next one. rd: the pad of the receive line.
        pulse_log2: a link pulse after
        2**pulse_log2 ticks of machine 3 (50 ns each) without a frame."""
        self.host = host
        rx, relay, tx = rx_progs[self.RX_PROGRAM], tx_progs["relay"], tx_progs[self.TX_PROGRAM]
        host.load_program(rx, 0)
        c = SMConfig.for_program(rx)
        c.set_jmp_pin(R.VPIN_LINE).set_set_pins(R.VPIN_CRC_LSB, 1).set_in_pins(R.VPIN_CRC_OK)
        c.set_in_shift(True, True, self.PUSH_BITS).set_out_shift(False, False, 32).set_fifo_join("rx")
        if self.STORE_RX:
            c.set_host_width(16, rx_top=True)
        c.set_mov_status(False, 0).set_status_irq(self.NEXT)         # STATUS: all ones while flag 5 is up
        c.set_clkdiv_int_frac(1).set_coder().set_crc()
        c.set_watchdog(rx.public["end"], 3)                          # no bit for 8 clocks, two bit times
        host.sm_init(0, c)
        self._idle = rx.public["idle"]   # before it: waiting for the host
        for sm in (1, 2):
            host.load_program(relay, sm)
            c = SMConfig.for_program(relay)
            c.set_clkdiv_int_frac(1).set_out_shift(True, True, 32)
            c.set_tx_link(sm == 2 or not self.STORE_RX)    # machine 1 must leave machine 0's pushes to STREAM_RX
            host.sm_init(sm, c)
        host.load_program(tx, 3)
        c = SMConfig.for_program(tx)
        c.set_out_pins(td, 2).set_set_pins(td, 2).set_sideset_pins(R.VPIN_CRC_LSB)
        c.set_out_shift(True, True, 32).set_fifo_join("tx").set_clkdiv_int_frac(2)   # a tick is 50 ns
        c.set_coder().set_crc(not self.HOST_FCS)
        if pulse_log2 is not None:
            c.set_watchdog(tx.public["beat"], pulse_log2)
        host.sm_init(3, c)
        self._tx_cfg = c                 # machine 3 takes from the queue only while it sends (set_tx_link)
        for which in (0, 1):
            host.crc_config(which, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True, send_inverted=True)
        host.coder_config(nrzi=False, stuff=0, idle=0, pair=rd, manchester=True)
        host.set_enabled(0b1111)
        self.listening = False

    # ---- receiving -----------------------------------------------------
    def listen(self):
        """Take the next frame that arrives."""
        self.host.bus.write(R.IRQ_FORCE, 1 << self.NEXT)
        self.listening = True

    def poll(self):
        """None while no frame has ended. Else (frame, good): the frame
        without its CRC, and whether it is whole: a good CRC over a whole
        number of bytes. Then the chip takes no other frame until
        `listen()`."""
        n = self._received_bits()
        if n is None:
            return None
        words = [self.host.get_blocking(2) for _ in range(n // 32 + 2)]
        good = words.pop() >> 30 & 1                                     # the last word: the CRC unit's verdict
        # (A last word that is not full has its bits at the top, not where
        # these bytes are taken from. It holds at most three bytes, and they
        # are bytes of the CRC, which is cut off here.)
        data = b"".join(w.to_bytes(4, "little") for w in words)[:n // 8]
        self.listening = False
        return data[:-4], bool(good and n % 8 == 0 and 32 <= n <= self.ROOM)

    def _received_bits(self):
        bus = self.host.bus
        if not self.listening or (bus.read(R.IRQ) >> self.NEXT) & 1 \
                or bus.read(R.sm_reg(0, R.SM_ADDR)) >= self._idle:
            return None
        left = bus.read(R.sm_reg(0, R.SM_DBG_X))
        return self.ROOM - left if left <= self.ROOM else self.ROOM + 1     # too long: X ran through

    def stop_listening(self):
        """Give up waiting for a frame (to send one). What has arrived of a
        frame so far is thrown away."""
        host = self.host
        if not self.listening:
            return
        host.set_enabled(0b0111, False)
        host.bus.write(R.IRQ, 1 << self.NEXT)
        host.sm_exec(0, isa.encode_set(isa.SET_PINS, 0))                 # CRC unit off
        host.sm_exec(0, isa.encode_jmp(isa.JMP_ALWAYS, 0))               # and back to `park`
        for sm in (0, 1, 2):
            host.sm_clear_fifos(sm)
            host.sm_restart(1 << sm)
        for sm in (1, 2):
            host.sm_exec(sm, isa.encode_jmp(isa.JMP_ALWAYS, 0))
        host.set_enabled(0b0111)
        self.listening = False

    # ---- sending ---------------------------------------------------------
    def send(self, frame):
        """Queue one frame (destination address first, no CRC) and send
        it. Shorter than the standard's 60 bytes: padded with zeros.
        Returns it as sent.

        This returns when the queue is free again, which is a little before
        the frame's end: its last 36 bytes are in machine 3 by then. So
        `listen()` can follow at once; `sent()` says when the frame has
        gone, all of it."""
        host, bus = self.host, self.host.bus
        frame = bytes(frame) + bytes(max(0, self.TX_MIN - len(frame)))
        if len(frame) > self.TX_MAX:
            raise ValueError("a frame of %d bytes does not fit the queue (%d)" % (len(frame), self.TX_MAX))
        while not self.sent():
            pass
        if not self.HOST_FCS:
            self.stop_listening()
        raw = frame + _fcs(frame) if self.HOST_FCS else frame
        bus.write(R.sm_reg(3, R.SM_EXTCTRL), self._tx_cfg.extctrl | (1 << R.EXTCTRL_TXLINK_LSB))
        for w in frame_words(raw):
            while host.tx_full(1):
                if self.HOST_FCS:
                    bus.idle(1)
            host.put(1, w)
        bus.write(R.IRQ_FORCE, 1 << self.GO)
        # Machine 3 must leave the queue before a frame can arrive, or it
        # would take that frame's words for its own. It may leave as soon as
        # machines 1 and 2 are empty: twice, a few clocks apart, because a
        # word on its way through a relay is in neither of its FIFOs.
        while True:
            # Uninterrupted register reads would starve STREAM_RX.
            if self.HOST_FCS:
                bus.idle(1)
            if not bus.read(R.FLEVEL) & self._QUEUE:
                bus.idle(16)
                if not bus.read(R.FLEVEL) & self._QUEUE:
                    break
        bus.write(R.sm_reg(3, R.SM_EXTCTRL), self._tx_cfg.extctrl)
        return frame

    _QUEUE = 0x00FFFF00                  # FLEVEL: the four FIFOs of machines 1 and 2

    def sent(self):
        """The frame given to `send()` has gone out, all of it."""
        bus = self.host.bus
        return not ((bus.read(R.IRQ) >> self.GO) & 1 or bus.read(R.sm_reg(3, R.SM_ADDR)) != 0)


class StoreEthernet(Ethernet):
    """Ethernet with a StoreHost and ethernet_store_rx.pio on machine 0.

    listen() reserves store words 0..760 until poll() or stop_listening().
    poll_raw() includes the FCS, poll() strips it as in Ethernet. Both
    return None until a frame ends, then (bytes, good) once. A bad frame
    yields the complete bytes captured, up to the limit. Further frames
    pass by until listen(). Sending still uses the queue on machines 1..3.
    """
    RX_PROGRAM = "ethernet_store_rx"
    STORE_RX = True
    PUSH_BITS = 16
    ROOM = 1518 * 8
    RX_MAX = ROOM // 8 - 4
    WORDS = ROOM // 16 + 2       # full words, one tail push, one CRC verdict

    def listen(self):
        if not self.listening:
            self.host.stream_rx(0, 0, self.WORDS)
            super().listen()

    def stop_listening(self):
        if self.listening:
            super().stop_listening()
            self.host.bus.write(R.STREAM_RX, 0)

    def poll_raw(self):
        # Even a tight polling loop must give the stream bus cycles to
        # drain the FIFO. SPI already has these between transactions.
        if self.listening:
            self.host.bus.idle(1)
        n = self._received_bits()
        if n is None:
            return None
        # X counts bits, including the FCS. A wrapped X means that even
        # the first excess bit arrived. Never use it as a store address.
        count = n // 16 + 2
        left, _ = self.host.stream_left(rx=True)
        if self.WORDS - left < count:       # last push still on its way to memory
            return None
        self.host.bus.write(R.STREAM_RX, 0)
        self.listening = False
        words = self.host.store_read(0, count)
        good = words.pop() & (1 << 14)
        tail = words.pop()
        # A partial push sits at the high end. Keep only whole bytes.
        remaining = n % 16
        if remaining >= 8:
            words.append(tail >> (16 - remaining))
        raw = b"".join(w.to_bytes(2, "little") for w in words)[:n // 8]
        return raw, bool(good and n % 8 == 0 and 64 * 8 <= n <= self.ROOM)

    def poll(self):
        result = self.poll_raw()
        if result is None:
            return None
        raw, good = result
        return raw[:-4], good


def _fcs(frame):
    # Reflected Ethernet CRC-32, including the zero padding. Works on
    # hosts without zlib. Only short replies use this path.
    reg = 0xffffffff
    for byte in frame:
        reg ^= byte
        for _ in range(8):
            reg = (reg >> 1) ^ (0xedb88320 if reg & 1 else 0)
    return (reg ^ 0xffffffff).to_bytes(4, "little")


class DuplexEthernet(StoreEthernet):
    """40 MHz full-duplex point-to-point. Include ethernet_duplex.pio
    with ethernet_tx.pio. Call listen() before send(). The receiver
    stays armed through queue filling and transmission, including FCS.
    TX is at most 100 bytes before FCS. RX keeps its 1518-byte limit
    including FCS. Rearm after poll_raw() returns a frame.
    """
    TX_PROGRAM = "ethernet_fcs_tx"
    HOST_FCS = True
    TX_MAX = 100

    def sent(self):
        self.host.bus.idle(1)
        return super().sent()


class BurstEthernet(DuplexEthernet):
    """Use ethernet_burst_rx for a finite capture without host rearming.
    One word per byte including FCS plus four per frame. Stop and rearm
    to recycle the store. A full stream never wraps over the first frame.
    """
    RX_PROGRAM = "ethernet_burst_rx"
    PUSH_BITS = 8
    WORDS = 1023
    RX_MAX = WORDS - 8
    ROOM = (RX_MAX + 4) * 8

    def listen(self):
        if not self.listening:
            self._read = 0
            self._pending = []
            super().listen()

    def poll_raw(self):
        if not self.listening:
            return None
        self.host.bus.idle(1)
        left, running = self.host.stream_left(rx=True)
        total = self.WORDS - left
        if total > self._read:
            self._pending.extend(self.host.store_read(self._read, total - self._read))
            self._read = total
        words = self._pending
        if 0xffff in words:
            end = words.index(0xffff)
            if end + 2 < len(words):
                data = bytes(w >> 8 for w in words[:end - 1])
                bits, status = words[end + 1:end + 3]
                del words[:end + 3]
                return data, bool(status & 0x4000 and bits == 8 * len(data) and len(data) >= 64)
        if not running:
            raise OverflowError("capture full, stop and rearm")
        return None
