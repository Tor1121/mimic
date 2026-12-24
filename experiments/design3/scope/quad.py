# SPDX-License-Identifier: Apache-2.0
"""Full rate, four probes. Five jumpers return a rotating address to the pins."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

PROGRAMS = assemble(Path(__file__).with_name("quad.pio").read_text())
DEPTH = 4096


def arm(host):
    """Fresh chip. Tie only outputs 4..8 to inputs 11..15 respectively."""
    h = host
    h.set_enabled(15, False)
    h.bus.write(R.IRQ, 255)
    h.bus.write(R.IRQ_FORCE, 32)
    a, b, c, d = (PROGRAMS[key] for key in ("sample_four", "write_four", "address", "bank"))
    sampler = SMConfig.for_program(a).set_in_pins(0).set_in_shift(False, True, 16)
    writer = SMConfig.for_program(b).set_in_pins(11).set_jmp_pin(22)
    writer.set_tx_link().set_in_shift(False, True, 16).set_out_shift(True, False, 32)
    counter = SMConfig.for_program(c).set_out_pins(4, 5).set_jmp_pin(2)
    gray = SMConfig.for_program(d).set_clkdiv(4)
    for i, (program, cfg) in enumerate(((a,sampler), (b,writer), (c,counter), (d,gray))):
        h.load_program(program, i)
        h.sm_init(i, cfg)
    h.sm_set_pindirs(2, 0xf0, 0xf0)
    h.look_up(1, writes=True)
    h.enable_in_sync(15)


def physical(i):
    bank = i >> 5 & 31
    return ((bank ^ (bank >> 1)) << 5) | (i & 31)


def chronological(raw):
    if not raw & 1024:
        raise ValueError("missing write enable")
    group = raw >> 5 & 31
    group ^= group >> 1
    group ^= group >> 2
    group ^= group >> 4
    return group << 5 | raw & 31


def unpack(cursor, words):
    if type(cursor) is not int or cursor not in range(1024):
        raise ValueError("invalid cursor")
    if len(words) != 1024 or any(type(w) is not int or w not in range(65536) for w in words):
        raise ValueError("expected the whole store")
    return [words[physical(i)] >> shift & 15
            for i in range(cursor, cursor+1024) for shift in (12, 8, 4, 0)]


def read(h):
    if h.bus.read(R.IRQ) & 0xe0 != 0xe0:
        raise RuntimeError("no trigger")
    h.set_enabled(15, False)
    h.bus.idle(16)
    h.bus.write(R.STREAM_RX, 0)
    if h.bus.read(R.FDEBUG) & 3:
        raise RuntimeError("capture stalled")
    cursor = chronological(h.bus.read(R.sm_reg(1, R.SM_DBG_Y)))
    return unpack(cursor, h.store_read(0, 1024))
