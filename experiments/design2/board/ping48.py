"""Store-path ping at 48 MHz, with the same pins and reply limit as at 40 MHz."""
import eth_ping
import pace48
import witness
from mimic import regs as R
from mimic.drivers.ethernet import StoreEthernet, ethernet_fcs
from mimic.host import SMConfig

FILES = ("board48.py", "ping48.py", "pace48.py", "eth_ping.py", "programs.py",
         "pico_fpga.py", "witness.py", "mimic/host.py", "mimic/regs.py",
         "mimic/isa.py", "mimic/spi.py", "mimic/program.py", "mimic/drivers/ethernet.py")


class Port(StoreEthernet):
    TX_MAX = 100                     # before FCS, as in the 40 MHz store run

    def __init__(self, h):
        # Select tracking before enabling the line coder. Keep the original
        # receive program on machine 0. Stop the 40 MHz sender and relays.
        h.manchester_rx_clock(48, follow=True)
        super().__init__(h, eth_ping.TX, eth_ping.RX, 4, 6, pulse_log2=None)
        h.set_enabled(0b1110, False)

        # The two programs in ../paced48/pace.pio give five half-bits in
        # twelve clocks. Flag 7 reaches machine 3 on virtual input 23.
        h.load_program(pace48.marks, 1)
        h.sm_init(1, SMConfig.for_program(pace48.marks).set_clkdiv_int_frac(1))
        tx = pace48.paced
        h.load_program(tx, 3)
        cfg = SMConfig.for_program(tx)
        cfg.set_in_pins(23).set_edgesync().set_clkdiv_int_frac(2, 128)
        cfg.set_out_pins(4, 2).set_set_pins(4, 2).set_coder()
        cfg.set_fifo_join("tx").set_out_shift(True, True, 16)
        cfg.set_watchdog_ticks(tx.public["pulse"], 320000)  # about 16 ms
        h.sm_init(3, cfg)
        h.set_enabled(0b1010)

    def send(self, frame):
        # Keep words 0..760 free for reception. STREAM_TX ends at address
        # zero after wrapping past word 1023. The host supplies the FCS.
        if len(frame) > self.TX_MAX:
            raise ValueError("reply exceeds 100 bytes before FCS")
        body = frame + bytes(max(0, self.TX_MIN - len(frame)))
        raw = b"\x55" * 7 + b"\xd5" + body + ethernet_fcs(body)
        start = 1024 - (len(raw) + 1) // 2
        bus = self.host.bus
        while not self.sent():
            bus.idle(2)
        bus.idle(461)                # SPI itself leaves more than 96 bit times
        bus.write(R.STORE_PTR, start)
        for i in range(0, len(raw), 2):
            bus.write(R.STORE_DATA, int.from_bytes(raw[i:i+2], "little"))
        self.host.put(3, len(raw) * 8 - 1)
        bus.write(R.STREAM_TX, (1 << 31) | (3 << 28) | start)
        bus.idle(12)
        bus.write(R.IRQ_FORCE, 1 << self.GO)
        return body


def run(h):
    witness.files(FILES)
    h.clear()
    try:
        port = Port(h)
        port.listen()
        if h.bus.read(R.MRX_CLOCK) != 2 or not (h.bus.read(R.STREAM_RX) >> 31):
            raise RuntimeError("Check image, receiver clock and store")
        print("store listening, MRX_CLOCK 2")
        while True:
            got = port.poll()
            if got is None:
                continue
            frame, good = got
            port.listen()            # rearm before calculating either checksum
            reply = eth_ping.answer(frame) if good else None
            if reply is not None and len(reply) <= port.TX_MAX:
                port.send(reply)
                arp = reply[12:14] == b"\x08\x06"
                sender = frame[28:32] if arp else frame[26:30]
                print("answered", "ARP" if arp else "ping", "from",
                      ".".join(str(v) for v in sender))
    finally:
        h.bus.write(R.STREAM_TX, 0)
        h.bus.write(R.STREAM_RX, 0)
        h.clear()
