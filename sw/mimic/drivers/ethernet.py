"""10BASE-T Ethernet, sending: host driver for sw/examples/ethernet_tx.pio.

The four machines' FIFOs are one queue (FIFO links); the host fills it with
a frame at its own pace, raises a flag, and machine 3 sends the frame in one
burst: Manchester from the line coder, the frame check sequence from the CRC
unit. In between it sends link pulses, so that the port at the other end of
the cable keeps its link up. The chip's clock must be 20 MHz: a bit is two
clocks."""
from .. import regs as R
from ..host import SMConfig

PREAMBLE = (0x55555555, 0xD5555555)      # seven bytes 0x55 and the start-of-frame 0xD5, low bit first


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
        data = frame + bytes(-len(frame) % 4)
        words = [62 | ((len(frame) * 8 - 2) << 16)] + list(PREAMBLE)     # (no * in a list: MicroPython)
        words += [int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data), 4)]
        for w in words:
            while self.host.tx_full(0):
                pass
            self.host.put(0, w)
        self.host.bus.write(R.IRQ_FORCE, 1 << self.GO)
        return frame


class EthernetRx:
    """10BASE-T Ethernet, receiving: host driver for
    sw/examples/ethernet_rx.pio. The chip's clock must be 40 MHz: the
    Manchester receiver takes eight samples of a bit, two a clock.

    Machine 0 takes the bits from the receiver, the CRC unit checks them as
    they pass, and the four FIFOs, linked, hold the frame until the host has
    read it. One frame at a time: after a frame the chip takes no other
    until `listen()`."""
    LIMIT = 33 * 32                      # bits the queue holds: 33 words, and one word for the rest
    MAX = (LIMIT - 1) // 8 - 4           # so the longest frame, without its CRC, in bytes

    def __init__(self, host, progs, relay, rd):
        """progs: the assembled ethernet_rx.pio. relay: the program `relay`
        of ethernet_tx.pio. rd: the pad of the receive line."""
        self.host = host
        p = progs["ethernet_rx"]
        host.load_program(p, 0)
        c = SMConfig.for_program(p)
        c.set_jmp_pin(R.VPIN_LINE).set_set_pins(R.VPIN_CRC_LSB, 1)
        c.set_in_shift(True, True, 32).set_mov_status(False, 1)      # STATUS: all ones while the TX FIFO is empty
        c.set_clkdiv_int_frac(1).set_coder().set_crc()
        c.set_watchdog(p.public["end"], 3)                           # no bit for 8 clocks, two bit times
        host.sm_init(0, c)
        for sm in (1, 2, 3):
            host.load_program(relay, sm)
            c = SMConfig.for_program(relay)
            c.set_clkdiv_int_frac(1).set_out_shift(True, True, 32).set_tx_link()
            host.sm_init(sm, c)
        for which in (0, 1):
            host.crc_config(which, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True, send_inverted=True)
        host.coder_config(nrzi=False, stuff=0, idle=0, pair=rd, manchester=True)
        host.set_enabled(0b1111)
        self._waiting = 3                # the machine is at one of its first three instructions while it waits for us
        self.listen()

    def listen(self):
        """Take the next frame that arrives."""
        self.host.put(0, self.LIMIT - 1)

    def poll(self):
        """None while no frame has ended. Else (frame, good): the frame
        without its CRC, and whether it is whole: a good CRC over a whole
        number of bytes. Call `listen()` for the next."""
        host, bus = self.host, self.host.bus
        if not host.tx_empty(0) or bus.read(R.sm_reg(0, R.SM_ADDR)) >= self._waiting:
            return None
        left = bus.read(R.sm_reg(0, R.SM_DBG_X))
        good = (bus.read(R.PINS) >> R.VPIN_CRC_OK) & 1
        n = self.LIMIT - 1 - left if left < self.LIMIT else self.LIMIT       # too long: X ran through
        words = [host.get_blocking(3) for _ in range(n // 32 + 1)]
        words[-1] >>= (32 - n % 32) % 32                             # the bits of the last word are at its top
        data = b"".join(w.to_bytes(4, "little") for w in words)[:n // 8]
        return data[:-4], bool(good and n % 8 == 0 and n < self.LIMIT and n >= 32)
