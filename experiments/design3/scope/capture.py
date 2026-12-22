# SPDX-License-Identifier: Apache-2.0
"""Three-wire, one-sample-per-clock ring. Start with a reset chip."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

PROGRAMS = assemble(Path(__file__).with_name("record.pio").read_text())
DEPTH = 5120
HOLDOFF = DEPTH + 32
TRIGGERED, FROZEN, READY = 1, 2, 4


def arm(host, trigger="quiet", base=0):
    """Reserve SM0..2, flags 0..2 and the store. Leave the bus idle while armed."""
    if trigger not in ("quiet", "rising") or type(base) is not int or not 0 <= base <= 13:
        raise ValueError("choose quiet/rising and three contiguous pads")
    sample, write, detect = (PROGRAMS[name] for name in ("sample", "write_ring", trigger))
    source = SMConfig.for_program(sample).set_in_pins(base).set_in_shift(False, True, 30)
    sink = SMConfig.for_program(write).set_tx_link().set_jmp_pin(R.VPIN_IRQ_LSB)
    sink.set_in_shift(False, True, 16).set_out_shift(True, False, 32)
    stop = SMConfig.for_program(detect).set_in_pins(base).set_jmp_pin(base + 2)
    host.set_enabled(7, False)
    host.bus.write(R.IRQ, 7)
    for i, (prog, cfg) in enumerate(((sample, source), (write, sink), (detect, stop))):
        host.load_program(prog, i)
        host.sm_init(i, cfg)
    host.put(1, 1023)
    host.put(2, HOLDOFF)
    host.look_up(1, writes=True)
    host.enable_in_sync(7)


def unpack(next_word, words):
    """Input is physical SRAM order starting at 0. Return chronological samples."""
    if type(next_word) is not int or next_word not in range(0, 1024, 2):
        raise ValueError("invalid ring cursor")
    if len(words) != 1024 or any(type(w) is not int or not 0 <= w <= 65535 for w in words):
        raise ValueError("expected 1024 halfwords")
    data = words[next_word:] + words[:next_word]
    samples = []
    for i in range(0, len(data), 2):
        late, early = data[i:i+2]
        if (late >> 15) != (early & 1):
            raise ValueError("disagreement at the split between halfwords")
        samples.extend((w >> n) & 7 for w in (early, late) for n in (12, 9, 6, 3, 0))
    return samples


def retrieve(host):
    """Stop after freeze. Read status, cursor and all the data via the ordinary host."""
    if host.bus.read(R.IRQ) & 7 != READY | FROZEN | TRIGGERED:
        raise RuntimeError("recording has not finished")
    host.set_enabled(7, False)
    host.bus.idle(16)
    host.bus.write(R.STREAM_RX, 0)
    if host.bus.read(R.FDEBUG) & (3 << R.FDEBUG_RXSTALL_LSB):
        raise RuntimeError("sampling stalled")
    cursor = 1023 - host.bus.read(R.sm_reg(1, R.SM_DBG_Y))
    return cursor, host.store_read(0, 1024)


def read(host):
    return unpack(*retrieve(host))
