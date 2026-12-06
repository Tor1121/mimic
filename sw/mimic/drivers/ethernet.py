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
