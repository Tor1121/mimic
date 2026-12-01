"""Small helpers shared by the model tests."""
import os
import pathlib

import pytest

from mimic.asm import assemble, assemble_one
from mimic.host import Host, ModelBus, SMConfig
from mimic.model import Mimic

EXAMPLES = pathlib.Path(__file__).resolve().parents[1] / "examples"


OFFICIAL = os.environ.get("PIO_EXAMPLES")     # pico-examples/pio, a pinned checkout


def example(name):
    return assemble_one((EXAMPLES / f"{name}.pio").read_text())


def official(path, name):
    """A program from the official pico-examples tree, assembled as it is."""
    if not OFFICIAL:
        pytest.skip("PIO_EXAMPLES not set")
    return assemble((pathlib.Path(OFFICIAL) / path).read_text())[name]


def start(b, prog, sm=0, base=0, tx=(), enable=True, pc=None, **cfg):
    """Load a program (source text or assembled), configure the machine with
    pico-sdk-style settings given as keywords (in_pins=(4,), out_shift=(True,
    True, 8), ...), preload TX and enable."""
    if isinstance(prog, str):
        prog = assemble_one(prog)
    if prog.origin >= 0:
        assert prog.origin == 0, "a fixed origin other than 0 would need the window moved"
    b.host.load_program(prog, base)
    c = SMConfig.for_program(prog, base)
    for name, args in cfg.items():
        getattr(c, "set_" + name)(*args)
    b.host.sm_init(sm, c, initial_pc=prog.public.get("start", 0) if pc is None else pc)
    for word in tx:
        b.host.put(sm, word)
    if enable:
        b.host.set_enabled(1 << sm)
    return prog


def drive(b, sm, pins, dirs=None):
    """Make pins outputs with a starting level, as pio_sm_set_pins_with_mask /
    pio_sm_set_consecutive_pindirs do. `pins` maps pin number to level."""
    mask = sum(1 << p for p in pins)
    b.host.sm_set_pins(sm, sum(v << p for p, v in pins.items()), mask)
    b.host.sm_set_pindirs(sm, mask, mask)


def runs(wave):
    """Run-length encode a list of samples: [(level, length), ...]. The first
    and last runs are dropped, since they are cut off by the recording."""
    out = []
    for v in wave:
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return [tuple(r) for r in out[1:-1]]


def pulses(wave, level=1):
    """Lengths of the complete runs of `level`."""
    return [n for v, n in runs(wave) if v == level]


class Bench:
    """Model + host driver + a per-cycle record of the pads."""

    def __init__(self, pads=None, **kw):
        self.model = Mimic(**kw)
        self.pads_in = 0
        self.out = []     # pad_out per cycle
        self.oe = []
        self.bus = ModelBus(self.model, pads or (lambda: self.pads_in), self._trace)
        self.host = Host(self.bus, self.model.n_sm)

    def _trace(self, cycle, out, oe):
        self.out.append(out)
        self.oe.append(oe)

    def run(self, cycles):
        self.bus.idle(cycles)

    def wave(self, pin):
        return [(v >> pin) & 1 for v in self.out]


def decode_uart(wave, cycles_per_bit, idle=1):
    """Decode 8N1 frames from a list of per-cycle samples."""
    out = []
    i = 1
    n = len(wave)
    while i < n:
        if wave[i - 1] == idle and wave[i] != idle:          # start edge
            mid = i + cycles_per_bit // 2
            if mid + 9 * cycles_per_bit >= n:
                break
            assert wave[mid] != idle, "start bit glitch"
            byte = 0
            for b in range(8):
                byte |= wave[mid + (b + 1) * cycles_per_bit] << b
            assert wave[mid + 9 * cycles_per_bit] == idle, "framing error"
            out.append(byte)
            i = mid + 9 * cycles_per_bit
        else:
            i += 1
    return out
