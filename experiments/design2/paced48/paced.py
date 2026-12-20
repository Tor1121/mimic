"""Send a maximum-size 10BASE-T frame with the board clock at 48 MHz."""
from binascii import crc32
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.drivers.ethernet import StoreEthernet
from mimic.host import SMConfig
from mimic.store import WORDS


def encode(body):
    """Pack the preamble, frame and FCS into little-endian 16-bit words."""
    raw = b"\x55" * 7 + b"\xd5" + body + crc32(body).to_bytes(4, "little")
    words = [int.from_bytes(raw[i:i+2], "little") for i in range(0, len(raw), 2)]
    return len(raw) * 8, words


class Paced48:
    """Use after reset. Pass rd and examples for the optional 48 MHz receiver."""
    TX_MIN = 60
    TX_MAX = 1514
    WITH_RX = (WORDS - StoreEthernet.WORDS) * 2 - 12
    GO = 4

    def __init__(self, host, td, *, rd=None, examples=None, pulse_ticks=320000):
        if not 0 <= td <= 6:
            raise ValueError("The output pair needs two consecutive bidirectional pads")
        if rd is not None and (rd in (td, td + 1) or not 0 <= rd < 16 or examples is None):
            raise ValueError("Supply a separate receive pad and the program directory")
        if pulse_ticks is not None and not 8 <= pulse_ticks <= (1 << 24):
            raise ValueError("Allow time to wait for a complete group of ticks")
        self.host = host
        self.rx = None
        self.overlap = False
        if rd is None:
            host.coder_config(nrzi=False, stuff=0, manchester=True)
        else:
            host.manchester_rx_clock(48, follow=True)
            self.rx = StoreEthernet(host, assemble((examples / "ethernet_tx.pio").read_text()),
                                    assemble((examples / "ethernet_store_rx.pio").read_text()),
                                    td, rd, pulse_log2=None)
            # Keep just machine 0 from the original receive driver.
            host.set_enabled(0b1110, False)
        programs = assemble(Path(__file__).with_name("pace.pio").read_text())
        marks, tx = programs["marks"], programs["paced"]
        host.load_program(marks, 1)
        host.sm_init(1, SMConfig.for_program(marks).set_clkdiv_int_frac(1))
        host.load_program(tx, 3)
        cfg = SMConfig.for_program(tx)
        cfg.set_in_pins(23).set_edgesync().set_clkdiv_int_frac(2, 128)
        cfg.set_out_pins(td, 2).set_set_pins(td, 2).set_coder()
        cfg.set_fifo_join("tx").set_out_shift(True, True, 16)
        if pulse_ticks is not None:
            cfg.set_watchdog_ticks(tx.public["pulse"], pulse_ticks)
        host.sm_init(3, cfg)
        host.set_enabled(0b1010)

    def listen(self):
        if self.rx is None:
            raise RuntimeError("This port only sends")
        if self.overlap and not self.sent():
            raise RuntimeError("A long transmission still owns part of the receive buffer")
        self.rx.listen()

    def poll(self):
        if self.rx is None:
            raise RuntimeError("This port only sends")
        return self.rx.poll()

    def sent(self):
        bus = self.host.bus
        if bus.read(regs.IRQ) & (1 << self.GO) or bus.read(regs.sm_reg(3, regs.SM_ADDR)) != 0:
            bus.idle(2)  # give the store time to serve the streams during tight polling
            return False
        self.overlap = False
        return True

    def send(self, frame):
        """Start one transmission. Leave room for the largest receive while armed."""
        body = bytes(frame)
        if len(body) > self.TX_MAX:
            raise ValueError("At most 1514 bytes before the checksum")
        if len(body) > self.WITH_RX and self.rx and self.rx.listening:
            raise RuntimeError("A long transmission would overwrite the receive buffer")
        body = body.ljust(self.TX_MIN, b"\0")
        bits, words = encode(body)
        for _ in range(65536):
            if self.sent():
                break
        else:
            raise TimeoutError("The last frame did not finish")
        self.host.bus.idle(461)  # at least 96 bit times between frames
        start = WORDS - len(words)
        self.overlap = start < StoreEthernet.WORDS
        self.host.store_write(start, words)
        self.host.put(3, bits - 1)
        self.host.stream_tx(3, start, len(words))
        self.host.bus.idle(12)
        self.host.bus.write(regs.IRQ_FORCE, 1 << self.GO)
        return body
