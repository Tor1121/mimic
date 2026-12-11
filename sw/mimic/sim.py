"""A desk-top bench: the reference model, a host driver and a recording.

    from mimic.sim import Sim
    sim = Sim()
    sim.host.load_program(...)      # the same calls as on the chip
    sim.run(2000)
    sim.wave(4)                     # pin 4, one sample per clock
    sim.write_vcd("out.vcd", names={4: "tx"})   # open in GTKWave or Surfer

The model is the whole chip, the store included (`mimic.store`): `sim.host`
has `store_write`, `store_page`, `page_load`, `stream_tx` and the rest.
`Sim(store=False)` is the chip's four machines and units without it.

`Sim(spi=True)` puts the SPI port between host and model, so the script uses
the very bus class that drives the chip (`mimic.spi.SpiBus`) and time passes
as it would over SPI. `Sim(spi=True, write_clk_per_bit=4)` sends the
transactions that only write at a quarter of the chip's clock, twice the
speed of the rest.
"""

from .host import Host, ModelBus
from .model import Mimic
from .spi import SpiBus, SpiModel
from .store import MimicStore, StoreBus, StoreHost


class Sim:
    """`pads` is a callable returning the 16 pad input levels for the coming
    clock; without one, the attribute `pads_in` is used. Pads the chip drives
    read back as driven only if the caller arranges it (or sets
    SYSCFG.LOOPBACK, which does it inside the chip). `mid`: a callable for
    the pads half a clock before that, called first; only the Manchester
    receiver looks at it."""

    def __init__(self, pads=None, spi=False, clk_per_bit=8, mid=None, write_clk_per_bit=None, store=True,
                 **model_args):
        self.model = MimicStore(**model_args) if store else Mimic(**model_args)
        self.pads_in = 0
        self._pads = pads or (lambda: self.pads_in)
        self.out = []            # pad output level, per clock
        self.oe = []             # pad output enable, per clock
        self.inp = []            # pad input as given, per clock
        self.pc = []             # program counters, per clock
        self._seen = 0
        self.model_bus = (StoreBus if store else ModelBus)(self.model, self._sample, self._trace, mid)
        if spi:
            self.spi = SpiModel(self.model_bus, clk_per_bit, write_clk_per_bit)
            self.bus = SpiBus(self.spi.xfer, self.model_bus.idle, self.model.n_sm,
                              self.spi.xfer_write if write_clk_per_bit else None, self.spi.xfer_nibble)
        else:
            self.bus = self.model_bus
        self.host = (StoreHost if store else Host)(self.bus, self.model.n_sm)

    def _sample(self):
        self._seen = self._pads() & 0xFFFF
        return self._seen

    def _trace(self, cycle, out, oe):
        self.out.append(out)
        self.oe.append(oe)
        self.inp.append(self._seen)
        self.pc.append(tuple(sm.pc for sm in self.model.sm))

    def run(self, cycles):
        """Let `cycles` clocks pass with the host silent."""
        self.model_bus.idle(cycles)

    def wave(self, pin):
        """What the chip drives on a pad, one sample per clock."""
        return [(v >> pin) & 1 for v in self.out]

    def line(self, pin):
        """The level on the wire. Pins 0 to 7 are bidirectional pads: the
        chip's level when it drives the pad, the input's when it does not.
        Pins 8 to 15 are an output pad each (their inputs are separate pads),
        so this is the same as `wave`."""
        if pin >= 8:
            return self.wave(pin)
        return [((o if (e >> pin) & 1 else i) >> pin) & 1
                for o, e, i in zip(self.out, self.oe, self.inp)]

    def write_vcd(self, path, names=None, clk_hz=40e6, pins=None):
        """Write the recording as a VCD file. `names` maps pin numbers to
        signal names; `pins` limits which pins are written (default: those
        named, or all sixteen). A bidirectional pad the chip does not drive
        shows the input level given to the model."""
        names = dict(names or {})
        if pins is None:
            pins = sorted(names) if names else list(range(16))
        period_ns = max(1, round(1e9 / clk_hz))
        sigs = []                                    # (id, name, width, getter)
        code = iter("!#$%&'()*+,-./:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[]^_`abcdefghijklmnopqrstuvwxyz")
        for p in pins:
            name = names.get(p, "pin%d" % p)
            if p >= 8:                               # output pad and input pad are separate
                sigs.append((next(code), name, 1, lambda k, p=p: (self.out[k] >> p) & 1))
                sigs.append((next(code), name + "_in", 1, lambda k, p=p: (self.inp[k] >> p) & 1))
            else:
                sigs.append((next(code), name, 1, lambda k, p=p:
                             ((self.out[k] if (self.oe[k] >> p) & 1 else self.inp[k]) >> p) & 1))
                sigs.append((next(code), name + "_oe", 1, lambda k, p=p: (self.oe[k] >> p) & 1))
        for i in range(self.model.n_sm):
            sigs.append((next(code), "sm%d_pc" % i, 5, lambda k, i=i: self.pc[k][i]))
        with open(path, "w") as f:
            f.write("$timescale 1ns $end\n$scope module mimic $end\n")
            for ident, name, width, _ in sigs:
                f.write("$var wire %d %s %s $end\n" % (width, ident, name))
            f.write("$upscope $end\n$enddefinitions $end\n")
            last = {}
            for k in range(len(self.out)):
                changes = []
                for ident, _, width, get in sigs:
                    v = get(k)
                    if last.get(ident) != v:
                        last[ident] = v
                        changes.append("%d%s" % (v, ident) if width == 1
                                       else "b%s %s" % (bin(v)[2:], ident))
                if changes:
                    f.write("#%d\n%s\n" % (k * period_ns, "\n".join(changes)))
            f.write("#%d\n" % (len(self.out) * period_ns))
