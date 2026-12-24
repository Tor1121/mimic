# SPDX-License-Identifier: Apache-2.0
"""Arm a fresh chip for one PXX1 frame on pad 0 at 48 MHz, then read it back."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

PROGRAMS = assemble(Path(__file__).with_name("receive.pio").read_text())
MACHINES = ("pulse_width", "pulse_frame", "pulse_check")
PARKED = tuple(PROGRAMS[p].labels[label] for p, label in
               zip(MACHINES, ("parked", "stop", "halt"), strict=True))
CRC_ERROR, CRC_DONE, FLAGS, FRAMING_ERROR, WIDTH_ERROR = 4, 8, 16, 64, 128


def entry(address):
    """Build one word of the reflected 16-bit byte table."""
    value = address
    for _ in range(8):
        value = (value >> 1) ^ (0x8408 if value & 1 else 0)
    return value


TABLE = tuple(entry(i) for i in range(256))


def arm(host):
    """Set up SM0..2, IRQ flags, the CRC unit and the first 256 SRAM words."""
    programs = [PROGRAMS[name] for name in MACHINES]
    width, frame, check = [SMConfig.for_program(p) for p in programs]
    width.set_clkdiv(16).set_jmp_pin(0).set_in_pins(20).set_out_shift(True, False, 32)
    width.set_watchdog_ticks(programs[0].labels["bad"], 6)
    frame.set_fifo_join("rx").set_in_shift(False, True, 32).set_in_pins(16).set_jmp_pin(16)
    check.set_crc().set_in_pins(25).set_sideset_pins(24).set_jmp_pin(24)
    check.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    host.set_enabled(7, False)
    host.bus.write(R.IRQ, 0xff)
    for sm, cfg in enumerate((width, frame, check)):
        host.load_program(programs[sm], sm=sm)
        host.sm_init(sm, cfg)
    for instruction in PROGRAMS["pulse_count"].instructions:
        host.sm_exec(1, instruction)
    host.crc_config(0, 16, 1)
    host.store_write(0, TABLE)
    host.look_up(2)
    host.enable_in_sync(7)


def rearm(host):
    """After read() drains a complete frame. Keep PIO, OSR count and SRAM."""
    host.set_enabled(7, False)
    host.bus.write(R.IRQ, 0xff)
    host.bus.write(R.FDEBUG, 0xffffffff)
    for sm in range(3):
        host.sm_exec(sm, 0)  # JMP 0 while disabled
    host.enable_in_sync(7)


def read(host):
    """Read once, after the line has returned high. Partial words are diagnostic."""
    irq = host.bus.read(R.IRQ)
    pc = tuple(host.bus.read(R.sm_reg(i, R.SM_ADDR)) for i in range(3))
    errors = host.bus.read(R.FDEBUG)
    residue = host.crc_value(16)
    words = [host.get(1) for _ in range(host.rx_level(1))]
    # A blocking PULL on SM2 may wait for the store to answer.
    complete = (pc == PARKED and (irq & ~CRC_ERROR) == (CRC_DONE | FLAGS)
                and len(words) == 5 and words[4] < 65536
                and not errors & ~(1 << (R.FDEBUG_TXSTALL_LSB + 2)))
    data = b"".join(w.to_bytes(4, "big") for w in words[:4]) if complete else b""
    channels = []
    if complete:
        for i in range(3, 15, 3):
            pair = int.from_bytes(data[i:i+3], "little")
            channels.extend((pair & 4095, pair >> 12))
    return dict(irq=irq, pc=list(pc), debug=errors, words=words,
                complete=complete, residue=residue, accepted=complete and
                not (irq & CRC_ERROR) and residue == 0,
                body=data.hex(), wire_crc=words[4] if complete else None,
                model_id=data[0] if complete else None, channels=channels)
