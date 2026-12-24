# SPDX-License-Identifier: Apache-2.0
"""Scan a two-bank RGB panel while listening for eight-byte tiles."""
from copy import copy
from pathlib import Path

from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig


PROGRAMS = assemble(Path(__file__).with_name("panel.pio").read_text())
CLK, LAT, BLANK = 1 << 8, 1 << 9, 1 << 10
MODES = ("both", "inline", "sticky", "control", "selector")


def install(host, mode="both", *, stream=False):
    """One write-only image. The display content is unknown at setup."""
    if mode not in MODES:
        raise ValueError(mode)
    if mode != "control":
        host.pio_compat()
    host.manchester_rx_clock(48, follow=True)
    host.coder_config(nrzi=False, stuff=0, pair=6, manchester=True)
    host.crc_config(0, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True)
    for base, count, pin in ((10, 1, False), (0, 3, True), (3, 3, True)):
        host.bus.write(R.sm_reg(0, R.SM_PINCTRL), SMConfig().set_set_pins(base, count).pinctrl)
        host.sm_exec(0, isa.encode_set(isa.SET_PINDIRS if pin else isa.SET_PINS, (1 << count)-1))
    rx, backing, overlay, scan = PROGRAMS.values()
    if stream:
        rx = copy(rx)
        rx.instructions = list(rx.instructions)
        rx.instructions[rx.public["header"]] += 2  # two extra header words
    for i, p in enumerate((rx, backing, overlay, scan)):
        host.load_program(p, i)
    cfg = SMConfig.for_program(rx).set_in_pins(R.VPIN_CRC_OK).set_jmp_pin(R.VPIN_LINE)
    cfg.set_coder().set_crc().set_sideset_pins(R.VPIN_CRC_LSB)
    cfg.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
    host.sm_init(0, cfg.set_watchdog(rx.public["end"], 3))

    def layer(p):
        return SMConfig.for_program(p).set_out_shift(True, False, 32).set_tx_link().set_jmp_pin(R.VPIN_IRQ_LSB+4)

    host.sm_init(1, layer(backing).set_set_pins(0, 5).set_mov_status(False, 2))
    cfg = layer(overlay).set_out_pins(3, 3)
    cfg.set_out_special(mode != "inline", mode != "sticky", int(mode == "selector"))
    host.sm_init(2, cfg)
    host.sm_exec(2, isa.encode_set(isa.SET_X, 0))
    cfg = SMConfig.for_program(scan).set_set_pins(10, 1).set_out_pins(12, 4).set_sideset_pins(8)
    host.sm_init(3, cfg)
    host.set_enabled(15)
