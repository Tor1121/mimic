"""Addressed ordinary register writes on Mimic pads 0 (SCLK) and 1 (SDATA)."""

from pathlib import Path

from mimic.asm import assemble
from mimic.host import SMConfig

SOURCE = Path(__file__).with_name("mipi_rffe.pio").read_text()
PROGRAMS = assemble(SOURCE)


def start_master(host, program=PROGRAMS["rffe_master"]):
    """Configure SM0 on a fresh chip. Block in idle until a write is queued."""
    host.crc_config(0, width=1, poly=1, init_ones=True)
    cfg = SMConfig.for_program(program).set_crc().set_clkdiv(1)
    cfg.set_sideset_pins(0).set_set_pins(24, 2)
    cfg.set_out_pins(1, 1).set_out_shift(False, False, 32)
    host.load_program(program, 0)
    host.sm_init(0, cfg)
    host.sm_set_pins(0, 0, 3)
    host.sm_set_pindirs(0, 1, 3)
    host.set_enabled(1)


def write_register(host, usid, address, data):
    """Queue one write with space in TXF0. The chip supplies both parity bits."""
    if not (1 <= usid <= 15 and 0 <= address < 32 and 0 <= data < 256):
        raise ValueError("expected nonzero 4-bit SA, 5-bit register and 8-bit data")
    host.put(0, (usid << 28) | ((0x40 | address) << 20) | (data << 12))


def start_slave(host, usid):
    """Arm a separate chip for one ordinary write into store words 0..31."""
    if not 1 <= usid <= 15:
        raise ValueError("expected nonzero 4-bit SA")
    program = PROGRAMS["rffe_slave"]
    host.store_write(0, [0] * 32)
    host.crc_config(0, width=1, poly=1, init_ones=True)
    host.pin_match({0: 0, 1: 1})
    cfg = SMConfig.for_program(program).set_crc().set_clkdiv(1)
    cfg.set_sideset_pins(24).set_jmp_pin(24).set_in_pins(1)
    cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    host.load_program(program, 0)
    host.sm_init(0, cfg)
    host.put(0, (usid << 3) | 0b010)
    host.look_up(0, writes=True)
    host.set_enabled(1)
