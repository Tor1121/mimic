"""Non-blind AUD second attempt. Schedule branches by AUDCK cycle."""
from pathlib import Path

from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.store import WORDS
from verif.heldout.runs.aud.driver import HEADER, IDLE, bits_to_send

SOURCE = Path(__file__).with_name("burst.pio").read_text()
SYNC = 1 << 5


def encode(branches):
    """An iterable of (header cycle, address). A new branch preempts any pending data."""
    units = []
    start = -1
    before = pending = 0
    for cycle, address in branches:
        if cycle <= start:
            raise ValueError("branch cycles must increase")
        if cycle >= 2 * (WORDS - 1) or not 0 <= address < 2**32:
            raise ValueError("branch outside the burst or 32-bit address space")
        if cycle >= len(units):
            before = pending
        else:
            del units[cycle:]  # Keep the last completed address as the comparison.
        units.extend([SYNC | IDLE] * (cycle - len(units)))
        bits = bits_to_send(before, address)
        units.append(SYNC | HEADER[bits])
        units.extend((address >> i) & 15 for i in range(0, bits, 4))
        start, pending = cycle, address
    units.append(SYNC | IDLE)
    if len(units) % 2:
        units.append(SYNC | IDLE)
    if len(units) > 2 * (WORDS - 1):
        raise ValueError("trace exceeds store capacity")
    return [len(units) - 1] + [lo | hi << 8 for lo, hi in zip(units[::2], units[1::2])]


def transmit(host, branches, divider=8, edge="rising", source=SOURCE):
    """Run a finite trace from store on SM0. Return its length in AUDCK cycles."""
    words = encode(branches)
    prog = assemble(source)[edge]
    config = SMConfig.for_program(prog)
    config.set_out_pins(8, 6).set_sideset_pins(12)
    config.set_out_shift(True, True, 16).set_clkdiv(divider)
    host.load_program(prog, 0)
    host.sm_init(0, config)
    # A narrow stream with matching start and end pointers is empty.
    # Queue the count separately so the stream uses at most 1,023 words.
    host.put(0, words[0])
    host.store_write(0, words[1:])
    host.stream_tx(0, 0, len(words) - 1)
    host.set_enabled(1)
    return words[0] + 1
