"""Small helpers shared by the model tests."""
import pathlib

from mimic.asm import assemble_one
from mimic.host import Host, ModelBus
from mimic.model import Mimic

EXAMPLES = pathlib.Path(__file__).resolve().parents[1] / "examples"


def example(name):
    return assemble_one((EXAMPLES / f"{name}.pio").read_text())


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
