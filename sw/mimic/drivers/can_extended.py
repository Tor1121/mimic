"""Classical CAN, standard and extended frames together. Pass the programs
of can.pio and can_extended.pio merged by name. Service poll() often enough
to empty the eight-word receive FIFO (four to six words per frame)."""
from .. import regs as R
from ..host import SMConfig
from .can import CanTx, OURS


class ExtendedNode:
    def __init__(self, host, progs, txd, rxd, clk_hz=24e6, bitrate=500e3):
        self.host, self.rxd = host, rxd
        self.bad = self.own = 0
        self._words = []
        self.tx = CanTx(host, 0, 2, progs, txd, rxd, clk_hz, bitrate)
        div = clk_hz / (8 * bitrate)
        self._setup_rx(progs, div)
        ack = progs["can_ack"]
        host.load_program(ack, 3)
        a = SMConfig.for_program(ack)
        a.set_set_pins(txd, 1).set_jmp_pin(R.VPIN_CRC_OK).set_clkdiv(div)
        host.sm_init(3, a)
        host.bus.write(R.IRQ, 1)
        host.set_enabled(0b1010)

    def _setup_rx(self, progs, div):
        host, rxd = self.host, self.rxd
        rx = progs["can_extended_rx"]
        host.load_program(rx, 1)
        c = SMConfig.for_program(rx)
        c.set_in_pins(rxd).set_jmp_pin(rxd).set_sideset_pins(R.VPIN_CRC_EN)
        c.set_in_shift(False, True, 32).set_out_shift(True, False, 32).set_fifo_join("rx")
        c.set_clkdiv(div).set_edgesync().set_coder().set_crc().set_watchdog(rx.public["idle"], 6)
        host.sm_init(1, c)
        self._rx_config = c

    def send(self, ident, data=b"", rtr=False, extended=True):
        """Use extended=False for an 11-bit identifier, even on a mixed bus."""
        if rtr and data:
            raise ValueError("only DLC zero remote frames are supported")
        self.tx.send(ident, data, rtr, extended)

    def poll(self):
        """Advance TX and return (identifier, data, RTR, extended) for each reception."""
        self.tx.poll()
        return self._receive()

    def _receive(self):
        while not self.host.rx_empty(1):
            self._words.append(self.host.get(1))
        frames = []
        while len(self._words) >= 2:
            prefix, rest = self._words[:2]
            extended = bool(prefix & 1)
            ident = prefix >> 2
            if extended:
                ident = ident << 18 | rest >> 7
            remote = bool(rest & 64 if extended else prefix & 2)
            length = rest & 15
            full, tail = divmod(length * 8 + 16, 32)
            end = 4 + full
            if len(self._words) < end:
                break
            chunk, self._words = self._words[:end], self._words[end:]
            status = chunk[-1] << self.rxd
            if not status & (1 << R.VPIN_CRC_OK) or length > 8 or (remote and length):
                self.bad += 1
            elif status & (1 << (R.VPIN_IRQ_LSB + OURS)):
                self.own += 1
            else:
                stream = 0
                for word in chunk[2:-2]:
                    stream = stream << 32 | word
                data = ((stream << tail | chunk[-2]) >> 16).to_bytes(length, "big")
                frames.append((ident, data, remote, extended))
        return frames
