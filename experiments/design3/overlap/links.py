# SPDX-License-Identifier: Apache-2.0
"""One armed interrupt IN endpoint and a receive/transmit pair at 48 MHz."""
from pathlib import Path

from experiments.design2.ethernet48.exchange import transmit_words
from experiments.design2.startup.last_read import SavedEthernet, saved
from mimic import isa, regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.store import WORDS

from live48 import Endpoint
from solo import Solo


LAB = Path(__file__).resolve().parents[2] / "design2"
TD, RD, GO = 4, 6, 7
TX_PAIR = 3 << TD
TX_SOURCE = LAB / "ethernet48" / "tx48.pio"


class _Receive(SavedEthernet):
    """Install just SM0, leaving the rest for USB and a separate transmitter."""

    def __init__(self, host, examples, *, wait_for_go=False):
        self.host = host
        self.listening = False
        host.manchester_rx_clock(48, follow=True)
        p = saved(assemble((examples / "ethernet_store_rx.pio").read_text())[self.RX_PROGRAM])
        self._idle = p.public["idle"]
        host.load_program(p, 0)
        cfg = SMConfig.for_program(p)
        cfg.set_jmp_pin(regs.VPIN_LINE).set_set_pins(regs.VPIN_CRC_LSB, 1)
        cfg.set_in_pins(regs.VPIN_CRC_OK).set_in_shift(True, True, 16)
        cfg.set_out_shift(False, False, 32).set_fifo_join("rx").set_host_width(16, rx_top=True)
        cfg.set_status_irq(self.NEXT).set_coder().set_crc().set_watchdog(p.public["end"], 3)
        if wait_for_go:
            # Start outside WRAP. PC 31 falls through to PC 0 only on
            # GO. The normal end still wraps to the IRQ5 parking loop.
            # The stall watchdog also applies to WAIT. Route its
            # prelaunch timeouts back to WAIT. At the normal park
            # exit MOV Y, STATUS writes all ones for an armed IRQ5
            # and the receiver leaves Y alone until the frame ends.
            guard = [isa.encode_jmp(isa.JMP_NOT_Y, 31),
                     isa.encode_jmp(isa.JMP_ALWAYS, p.public["end"]),
                     isa.encode_wait(1, isa.WAIT_GPIO, GO)]
            host.load_program(guard, 0, offset=29)
            cfg.set_watchdog(29, 3)
        host.sm_init(0, cfg, initial_pc=31 if wait_for_go else 0)
        if wait_for_go:
            host.sm_exec(0, isa.encode_set(isa.SET_Y, 0))
        host.crc_config(0, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True)
        host.coder_config(nrzi=False, stuff=0, pair=RD, manchester=True)
        host.set_enabled(1)


class Links:
    """After reset, arm one incoming and one independent outgoing frame.

    The host precomputes the USB and Ethernet replies. Pulse pad 7 high
    once for eight clocks. Keep it low during setup. The receiver stays
    armed until the first frame ends. When the two buffers overlap,
    reception starts only on the trigger. Read once after traffic.
    Rearm between independent trials with disjoint buffers only.
    """

    def __init__(self, host, examples, address, endpoint, report, toggle, send, *, short=False):
        maximum = 117 if short else 1514
        if not 60 <= len(send) <= maximum:
            raise ValueError("supply a 60 to %d byte body before FCS" % maximum)
        self.host = host
        self.shared = (len(send) + 13) // 2 + _Receive.WORDS > WORDS
        self._rx = _Receive(host, examples, wait_for_go=self.shared)
        self.usb = Endpoint(host, address, endpoint)
        self.usb.queue(report, toggle)
        self.solo = None
        if short:
            self._short(send)
        else:
            self.solo = Solo(host, send, alongside=True)
            self.tx_words = self.solo.words
        self._rx.listen()
        host.clkdiv_restart(8)

    def _short(self, send):
        host = self.host
        p = assemble(TX_SOURCE.read_text())["tx48"]
        assert p.instructions[0] == isa.encode_wait(1, isa.WAIT_IRQ, 4)
        # A pin starts the existing sender so SPI can be silent even
        # during its first bit. Do not change its packaged source file.
        host.load_program([isa.encode_wait(1, isa.WAIT_GPIO, GO)] + p.instructions[1:], 3)
        cfg = SMConfig.for_program(p).set_set_pins(TD, 2).set_out_pins(TD, 2)
        cfg.set_out_shift(True, True, 16).set_fifo_join("tx")
        host.sm_init(3, cfg)
        host.set_enabled(1 << 3)
        words = transmit_words(bytes(send))
        if self._rx.WORDS + len(words) > WORDS:
            raise ValueError("transmit buffer overlaps receive")
        self.tx_words = len(words)
        host.store_write(self._rx.WORDS, words)
        self._preload()

    def _preload(self):
        self.host.put(3, self.tx_words * 4 // 5 - 1)
        self.host.stream_tx(3, self._rx.WORDS, self.tx_words)
        self.host.bus.idle(24)

    def rearm(self, report, toggle):
        """In a quiet gap, reuse one preloaded frame and any unclaimed report.

        Complete readout of the last receive and wait for the last TX
        to end before calling. If the USB host never polled, the old
        report remains pending. A transmit trigger must stay low.
        """
        host = self.host
        if self.shared:
            raise RuntimeError("receive may have overwritten transmit data")
        if self.solo:
            if self.solo.sent():
                self.solo.queue()
            elif host.bus.read(regs.sm_reg(3, regs.SM_ADDR)) != self.solo.park:
                raise RuntimeError("transmitter still working")
        elif host.bus.read(regs.sm_reg(3, regs.SM_ADDR)):
            raise RuntimeError("transmitter still working")
        elif host.stream_left() == (0, False) and host.tx_empty(3):
            self._preload()
        if not host.bus.read(regs.IRQ) & (1 << 6):
            self.usb.queue(report, toggle)
        if not self._rx.listening:
            self._rx.listen()
        host.clkdiv_restart(8)

    def read(self):
        return self._rx.poll_raw()
