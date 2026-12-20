"""Record a bounded run of bus addresses on one machine, without the store."""
from pathlib import Path
from typing import NamedTuple

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig


def program():
    return assemble(Path(__file__).with_name("observe.pio").read_text())["observe"]


def configuration(prog, joined):
    cfg = SMConfig.for_program(prog)
    cfg.set_in_pins(2).set_in_shift(False, False, 32)
    cfg.set_fifo_join("rx" if joined else "none")
    cfg.set_mov_status(True, 8 if joined else 4)
    return cfg


class Trace(NamedTuple):
    values: tuple
    overrun: bool


def unpack(word, bits):
    """In a partial word the first pair is the highest occupied pair."""
    if bits not in range(0, 33, 2):
        raise ValueError("Expected an even number of bits from 0 through 32")
    return tuple((word >> shift) & 3 for shift in range(bits - 2, -1, -2))


class Recorder:
    """Reserve the machine for this capture. Leave the strobe high while arming and reading."""

    def __init__(self, host, sm=3, joined=True):
        if sm not in range(4):
            raise ValueError("Use a machine from 0 through 3")
        self.host, self.sm = host, sm
        self.words = 8 if joined else 4
        self.prog = program()
        self.cfg = configuration(self.prog, joined)
        self.armed = False

    @property
    def capacity(self):
        return 16 * (self.words + 1)

    def arm(self):
        """Clear the old recording and begin watching for a low strobe."""
        if self.armed:
            raise RuntimeError("Call stop before arming again")
        h, sm = self.host, self.sm
        h.set_enabled(1 << sm, False)
        h.load_program(self.prog, sm)
        h.sm_init(sm, self.cfg)
        h.set_enabled(1 << sm)
        h.bus.idle(4)
        self.armed = True

    def stop(self):
        """Stop after the last strobe and return both the prefix and a loss flag."""
        if not self.armed:
            raise RuntimeError("Arm before reading")
        h, sm = self.host, self.sm
        h.bus.idle(10)
        h.set_enabled(1 << sm, False)
        self.armed = False

        def read(reg):
            return h.bus.read(regs.sm_reg(sm, reg))

        pc = read(regs.SM_ADDR)
        labels = self.prog.public
        if pc not in (labels["ready"], labels["full"], labels["excess"]):
            raise RuntimeError("Strobe was still active")
        data = ()
        while not h.rx_empty(sm):
            data += unpack(h.get(sm), 32)
        tail = read(regs.SM_DBG_STATE) & 63
        data += unpack(read(regs.SM_DBG_ISR), tail)
        if (len(data) == self.capacity) != (pc != labels["ready"]):
            raise RuntimeError("Incomplete recording")
        return Trace(data, pc == labels["excess"])
