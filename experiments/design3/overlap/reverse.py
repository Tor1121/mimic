# SPDX-License-Identifier: Apache-2.0
"""One-shot Ethernet to interrupt IN. The host never sees the report."""
from pathlib import Path

from live48 import DM, PID, SYNC, _pack, _symbols, install_match
from mimic import isa, regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.store import VPIN_PAGE_LSB


PROGS = assemble(Path(__file__).with_suffix(".pio").read_text())


def paged(program):
    cfg = SMConfig.for_program(program).set_set_pins(VPIN_PAGE_LSB, 5)
    cfg.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
    return cfg


class Wiring:
    def install(self, host, address, endpoint, receiver, pages, *, header=None, sender=None,
                encoder=None, prefetch=False, ack_timeout=36):
        self.host = host
        host.manchester_rx_clock(48, follow=True)
        host.coder_config(nrzi=False, stuff=0, pair=6, manchester=True)
        host.crc_config(0, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True)
        host.crc_config(1, 16, 0x8005, init_ones=True, send_inverted=True)
        for index, page in pages.items():
            host.store_page(index, page)

        p = receiver
        host.load_program(p, 0)
        cfg = paged(p).set_in_pins(regs.VPIN_CRC_OK).set_jmp_pin(regs.VPIN_LINE)
        cfg.set_coder().set_crc().set_sideset_pins(regs.VPIN_CRC_LSB)
        cfg.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
        cfg.set_watchdog(p.public["end"], 3)
        if encoder is not None:
            cfg.set_wrap(0, 31)
        if header is None:
            cfg.set_status_irq(5)
        host.sm_init(0, cfg)
        if header is not None:
            host.put(0, header << 16)

        p = encoder if encoder is not None else PROGS["expand8"]
        host.load_program(p, 1)
        cfg = paged(p).set_tx_link().set_mov_status(False, 1)
        if encoder is not None:
            cfg.set_wrap(0, 31)
        cfg.set_in_shift(True, True, 32).set_out_shift(True, False, 32)
        cfg.set_in_pins(DM).set_jmp_pin(regs.VPIN_MATCH)
        cfg.set_watchdog_ticks(0, ack_timeout)
        host.sm_init(1, cfg)

        p = sender if sender is not None else PROGS["stream8"]
        host.load_program(p, 2)
        cfg = SMConfig.for_program(p).set_wrap(p.public["fetch"], 1)
        cfg.set_set_pins(DM, 2).set_sideset_pins(DM).set_out_pins(DM, 2)
        cfg.set_fifo_join("tx").set_status_irq(6).set_tx_link()
        if sender is not None:
            cfg.set_jmp_pin(DM)
        cfg.set_out_shift(True, False, 32)
        host.sm_init(2, cfg, initial_pc=p.public["quiet"])
        host.put(2, _pack(_symbols([SYNC, PID["NAK"]])))
        host.sm_exec(2, isa.encode_pull())
        host.sm_exec(2, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR))
        host.sm_exec(2, isa.encode_set(isa.SET_PINS, 2))

        install_match(host, address, endpoint, sm=3, prefetch=prefetch)
        host.set_enabled(15)


class Reverse(Wiring):
    """Load on a fresh chip. One 60-byte Ethernet body supplies the last
    eight bytes. A short frame, a long frame, or a bad FCS does not
    publish anything. No filtering by address or EtherType. Reset before
    the next frame. The host can check acceptance and ACK afterwards.
    """
    def __init__(self, host, address, endpoint, toggle=0):
        if toggle not in (0, 1):
            raise ValueError("expected DATA0 or DATA1")
        pages = {1: PROGS["pack8"], 2: PROGS["listen_ack"]}
        header = SYNC | PID["DATA%d" % toggle] << 8
        self.install(host, address, endpoint, PROGS["take8"], pages, header=header)

    def acknowledged(self):
        bus = self.host.bus
        if not bus.read(regs.IRQ) & 2:
            return False
        first = bus.read(regs.sm_reg(1, regs.SM_DBG_Y)) & 3
        tail = bus.read(regs.sm_reg(1, regs.SM_DBG_ISR)) & ~3
        end = bus.read(regs.sm_reg(1, regs.SM_DBG_X)) & 3
        return end == 2 and (first | tail) == _pack(_symbols([SYNC, PID["ACK"]]))

    def rejected(self):
        return bool(self.host.bus.read(regs.IRQ) & 16)
