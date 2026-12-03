"""An assembled program: what the assembler produces and the host library loads.

This module is kept free of anything MicroPython lacks, so a program assembled
on a PC (`mimic-asm -f py`) can be imported on the board that drives the chip.
"""

from . import isa


class Program:
    def __init__(self, name, instructions=None, origin=-1, wrap_target=0, wrap=0,
                 sideset_size=0, sideset_opt=False, sideset_pindirs=False,
                 public=None, pio_version=0):
        self.name = name
        self.instructions = list(instructions or [])
        self.origin = origin                # -1: relocatable
        self.wrap_target = wrap_target
        self.wrap = wrap
        self.sideset_size = sideset_size    # PINCTRL.SIDESET_COUNT (includes the opt bit)
        self.sideset_opt = sideset_opt
        self.sideset_pindirs = sideset_pindirs
        self.public = dict(public or {})    # public defines and labels
        self.pio_version = pio_version
        # Filled in by the assembler; not needed to run the program.
        self.symbols = {}                   # every define and label
        self.labels = {}
        self.lines = []                     # source line per instruction
        self.config = {}                    # .in/.out/.set/.fifo/... hints

    @property
    def sideset_bits(self):
        """Number of side-set data bits (excluding the optional enable bit)."""
        return self.sideset_size - (1 if self.sideset_opt else 0)

    def listing(self):
        out = []
        for addr, word in enumerate(self.instructions):
            text = isa.disassemble(word, self.sideset_size, self.sideset_opt)
            out.append("%2d: %04x  %s" % (addr, word, text))
        return "\n".join(out)

    def to_source(self):
        """Python source of a constructor call that rebuilds this program."""
        words = ", ".join("0x%04x" % w for w in self.instructions)
        return ("Program(%r, [%s], origin=%d, wrap_target=%d, wrap=%d, sideset_size=%d, "
                "sideset_opt=%r, sideset_pindirs=%r, public=%r, pio_version=%d)"
                % (self.name, words, self.origin, self.wrap_target, self.wrap,
                   self.sideset_size, self.sideset_opt, self.sideset_pindirs,
                   dict(sorted(self.public.items())), self.pio_version))

    def __eq__(self, other):
        return isinstance(other, Program) and self.to_source() == other.to_source()

    def __repr__(self):
        return self.to_source()
