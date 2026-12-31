"""Answer `ping` over an Ethernet cable at 48 MHz, the clock that full-speed USB needs.

    >>> import eth_ping48
    >>> host = eth_ping48.connect()      (the 48 MHz image, revision de10_mimic_48)
    >>> eth_ping48.run(host)

The wiring, the address and what gets an answer are those of eth_ping.py. Two
things differ. The receiver uses its 48 MHz setting. And a half bit is 2.4
clocks, so machines 1 and 3 send with the programs of eth_ping48.pio. The reply
goes out from the chip's memory, and a new frame can come in meanwhile.

On December 21, 2026, this method answered 300 pings of 300 on a trial version
of the chip. sw/tests/test_eth_ping48.py runs it on the chip as it is now.
"""
import eth48_programs
import eth_ping
from mimic import regs as R
from mimic.drivers.ethernet import StoreEthernet, ethernet_fcs
from mimic.host import SMConfig

FILES = ("eth_ping48.py", "eth48_programs.py", "eth_ping.py", "programs.py", "pico_fpga.py", "witness.py",
         "mimic/host.py", "mimic/regs.py", "mimic/isa.py", "mimic/spi.py", "mimic/program.py",
         "mimic/drivers/ethernet.py")


def connect():
    """The board's chip, checked: it answers three times and has the 48 MHz receiver."""
    import pico_fpga
    host = pico_fpga.connect(clk_hz=48000000, spi_hz=1000000)
    for _ in range(3):
        if host.bus.read(R.ID) != R.ID_VALUE:
            raise RuntimeError("Check the SPI wires and the reset")
    host.clear()
    host.manchester_rx_clock(48, follow=True)
    host.clear()
    print("48 MHz receiver found")
    return host


class Port(StoreEthernet):
    TX_MAX = 100                         # before the FCS, as at 40 MHz

    def __init__(self, host, td=4, rd=6, link_pulses=320000):
        host.manchester_rx_clock(48, follow=True)       # before the line coder is on
        super().__init__(host, eth_ping.TX, eth_ping.RX, td, rd, pulse_log2=None)
        host.set_enabled(0b1110, False)                 # the 40 MHz sender goes
        marks, paced = eth48_programs.marks, eth48_programs.paced
        host.load_program(marks, 1)
        host.sm_init(1, SMConfig.for_program(marks).set_clkdiv_int_frac(1))
        host.load_program(paced, 3)
        cfg = SMConfig.for_program(paced)
        cfg.set_in_pins(23).set_edgesync().set_clkdiv_int_frac(2, 128)     # flag 7 is input 23
        cfg.set_out_pins(td, 2).set_set_pins(td, 2).set_coder()
        cfg.set_fifo_join("tx").set_out_shift(True, True, 16)
        if link_pulses:
            cfg.set_watchdog_ticks(paced.public["pulse"], link_pulses)     # ticks of 2.4 clocks: 16 ms
        host.sm_init(3, cfg)
        host.set_enabled(0b1010)

    def send(self, frame):
        """Queue one frame. Memory words 0 to 760 stay free for reception."""
        if len(frame) > self.TX_MAX:
            raise ValueError("a frame of %d bytes does not fit (%d)" % (len(frame), self.TX_MAX))
        body = bytes(frame) + bytes(max(0, self.TX_MIN - len(frame)))
        raw = b"\x55" * 7 + b"\xd5" + body + ethernet_fcs(body)
        start = 1024 - (len(raw) + 1) // 2              # the stream ends as it passes word 1023
        bus = self.host.bus
        while not self.sent():
            bus.idle(2)
        bus.idle(461)                                   # 96 bit times between frames
        bus.write(R.STORE_PTR, start)
        for i in range(0, len(raw), 2):
            bus.write(R.STORE_DATA, int.from_bytes(raw[i:i + 2], "little"))
        self.host.put(3, len(raw) * 8 - 1)
        bus.write(R.STREAM_TX, (1 << 31) | (3 << 28) | start)
        bus.idle(12)
        bus.write(R.IRQ_FORCE, 1 << self.GO)
        return body


def run(host, td=4, rd=6, log=print, count=None, wait=None, link_pulses=320000):
    """Answer what arrives, for ever, or until `count` answers have started."""
    if wait is None:
        import witness
        witness.files(FILES)
    host.clear()
    port = Port(host, td, rd, link_pulses)
    port.listen()
    if host.bus.read(R.MRX_CLOCK) != 2 or not host.bus.read(R.STREAM_RX) >> 31:
        raise RuntimeError("Check the image: no 48 MHz receiver or no memory")
    log("listening at 48 MHz")
    done = 0
    while count is None or done < count:
        got = port.poll()
        if got is None:
            if wait is not None:
                wait()
            continue
        frame, good = got
        port.listen()                                   # before working out the reply
        reply = eth_ping.answer(frame) if good else None
        if reply is None or len(reply) > port.TX_MAX:
            continue
        port.send(reply)
        done += 1
        arp = reply[12:14] == b"\x08\x06"
        log("answered", "ARP" if arp else "ping", "from",
            ".".join(str(v) for v in (frame[28:32] if arp else frame[26:30])))
    return port
