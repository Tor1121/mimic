"""Receive a full frame and answer a short one on the 48 MHz trial."""
from binascii import crc32
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.drivers.ethernet import StoreEthernet
from mimic.host import SMConfig
from mimic.store import WORDS


def transmit_words(body):
    """Two pad levels for each half bit. Five words make four groups of five bits."""
    payload = b"\x55" * 7 + b"\xd5" + body + crc32(body).to_bytes(4, "little")
    words = []
    for byte in payload:
        for nibble in (byte & 15, byte >> 4):
            # A one goes from 10 to 01 on TD- and TD+. A zero falls.
            words.append(sum((6 if nibble & (1 << i) else 9) << (4*i) for i in range(4)))
    words.append(0x0555)   # three bit times high, then both pins low
    words.extend([0] * (-len(words) % 5))
    return words


def program(path):
    return assemble(path.read_text())


class Exchange48(StoreEthernet):
    """Keep RX in the original low 761 words and TX in the unused part of the store."""
    TX_WORDS = (WORDS - StoreEthernet.WORDS) // 5 * 5
    TX_MAX = (TX_WORDS - 1) // 2 - 12

    def __init__(self, host, examples, td, rd, *, pulse_ticks=768000):
        """Load after reset. The caller supplies the rxfast tree's sw/examples directory."""
        host.manchester_rx_clock(48, follow=True)
        super().__init__(host, program(examples / "ethernet_tx.pio"),
                         program(examples / "ethernet_store_rx.pio"), td, rd, pulse_log2=None)
        # The inherited TX is parked with its watchdog off. Replace it
        # before the first send. This program needs no relay machines.
        host.set_enabled(0b1110, False)
        tx = program(Path(__file__).with_name("tx48.pio"))["tx48"]
        host.load_program(tx, 3)
        cfg = SMConfig.for_program(tx)
        cfg.set_out_pins(td, 2).set_set_pins(td, 2).set_clkdiv_int_frac(1)
        cfg.set_out_shift(True, True, 16).set_fifo_join("tx")
        if pulse_ticks is not None:
            cfg.set_watchdog_ticks(tx.public["pulse"], pulse_ticks)
        host.sm_init(3, cfg)
        host.set_enabled(0b1000)

    def send(self, frame):
        """Return the padded body once transmission is started. Use sent() to wait for idle."""
        body = bytes(frame)
        if len(body) > self.TX_MAX:
            raise ValueError(f"At most {self.TX_MAX} bytes before the checksum")
        body += bytes(max(0, self.TX_MIN - len(body)))
        words = transmit_words(body)
        while not self.sent():
            self.host.bus.idle(1)
        # Even a direct host must leave 96 bit times between frames.
        self.host.bus.idle(461)
        self.host.store_write(self.WORDS, words)
        self.host.put(3, (len(words) * 4 // 5) - 1)
        self.host.stream_tx(3, self.WORDS, len(words))
        self.host.bus.idle(12)  # give the stream a head start on the first OUT
        self.host.bus.write(regs.IRQ_FORCE, 1 << self.GO)
        return body
