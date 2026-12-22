# SPDX-License-Identifier: Apache-2.0
"""Import an RP2040 pioasm image and its generated default configuration."""
import argparse
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
from struct import pack, unpack
import subprocess

from mimic import regs as R
from mimic.host import SMConfig


def _float32(x):
    return unpack("=f", pack("=f", x))[0]


def sdk_divider(value, *, nearest=True):
    """Return CLKDIV register fields as in pio_calculate_clkdiv8_from_float."""
    if not 1 <= value <= 65536:
        raise ValueError("divider must be in [1, 65536]")
    x = _float32(value)
    if nearest:
        x = _float32(x + 1 / 512)
    if x >= 65536:
        return 0, 0
    return int(x), int(x * 256) & 255


@dataclass(frozen=True)
class Image:
    name: str
    offset: int
    words: tuple
    labels: dict
    config: SMConfig
    constants: dict = field(default_factory=dict)

    @property
    def mask(self):
        return ((1 << len(self.words)) - 1) << self.offset

    def install(self, host, sm, *, entry=None, shared=False):
        """Write a stopped machine and initialize it. Leave it stopped."""
        if not 0 <= sm < host.n_sm:
            raise ValueError("invalid machine")
        pc = self.offset if entry is None else self.labels[entry]
        if not self.offset <= pc < self.offset + len(self.words):
            raise ValueError("entry is outside the program")
        target = (1 << host.n_sm) - 1 if shared else 1 << sm
        live = host.bus.read(R.CTRL)
        if live & target or host.bus.read(R.PAGE_LOAD) & target:
            raise RuntimeError("stop the target machines and finish any page loads first")
        if live != host._enable:
            raise RuntimeError("host enable mask is stale")
        if self.config.execctrl & (3 << 17):
            if not hasattr(R, "PIO_COMPAT") or not host.bus.read(R.PIO_COMPAT) & 1:
                raise RuntimeError("enable host.pio_compat(outputs=True) before installing")
        host.load_program(self.words, None if shared else sm, self.offset)
        host.sm_init(sm, self.config, initial_pc=pc)
        # On the legacy one-clock model bus the first read can be the
        # clock that executes sm_init's final JMP. Let that edge finish.
        addr = R.sm_reg(sm, R.SM_ADDR)
        if host.bus.read(addr) != pc and host.bus.read(addr) != pc:
            raise RuntimeError("initial JMP did not reach its destination")


def _default(p, offset):
    cfg = SMConfig().set_wrap(offset + p["wrapTarget"], offset + p["wrap"])
    if side := p["sideset"]:
        if not int(side["optional"]) <= side["size"] <= 5:
            raise ValueError("invalid side-set size")
        cfg.set_sideset(side["size"], side["optional"], side["pindirs"])
    if inp := p["in"]:
        if inp["pinCount"] != 32 or not 0 <= inp["threshold"] <= 32:
            raise ValueError("invalid RP2040 IN configuration")
        cfg.set_in_shift(inp["right"], inp["autopush"], inp["threshold"])
    if out := p["out"]:
        if not 0 <= out["pinCount"] <= 32 or not 0 <= out["threshold"] <= 32:
            raise ValueError("invalid RP2040 OUT configuration")
        cfg.set_out_pins(0, out["pinCount"])
        cfg.set_out_shift(out["right"], out["autopull"], out["threshold"])
    if p["setCount"] is not None:
        if not 0 <= p["setCount"] <= 5:
            raise ValueError("invalid SET count")
        cfg.set_set_pins(0, p["setCount"])
    if status := p["movStatus"]:
        choices = {"STATUS_TX_LESSTHAN": False, "STATUS_RX_LESSTHAN": True}
        if status["type"] not in choices:
            raise ValueError("invalid RP2040 STATUS source")
        cfg.set_mov_status(choices[status["type"]], status["n"])
    if join := p["fifoConfig"]:
        if join not in ("PIO_FIFO_JOIN_TX", "PIO_FIFO_JOIN_RX"):
            raise ValueError("invalid RP2040 FIFO join")
        cfg.set_fifo_join(join[-2:].lower())
    if div := p["clockDiv"]:
        if div["int"] == 0 and div["frac"] != 0:
            raise ValueError("divider 65536 requires zero fractional bits")
        cfg.set_clkdiv_int_frac(div["int"], div["frac"])
    return cfg


def convert(document, name=None, *, offset=None, used=0):
    """Place one pioasm JSON program. 'used' marks occupied instruction slots."""
    matches = [p for p in document["programs"] if name is None or p["name"] == name]
    if len(matches) != 1:
        raise ValueError("select one program by name")
    p, = matches
    if p["pioVersion"] != 0:
        raise ValueError("requires an RP2040 program")
    words = [int(row["hex"], 16) for row in p["instructions"]]
    size = len(words)
    if not 1 <= size <= 32 or any(not 0 <= w <= 65535 for w in words):
        raise ValueError("need 1–32 instruction words of 16 bits")
    if not 0 <= used < 2**32 or not -1 <= p["origin"] < 32:
        raise ValueError("invalid occupancy mask or program origin")
    if p["origin"] >= 0:
        if offset not in (None, p["origin"]):
            raise ValueError("offset conflicts with .origin")
        offset = p["origin"]
    choices = range(32 - size, -1, -1) if offset is None else [offset]
    for off in choices:
        if 0 <= off <= 32 - size and not used & (((1 << size) - 1) << off):
            break
    else:
        raise ValueError("no space at a compatible offset")
    for i, word in enumerate(words):
        if word >> 13 == 0:
            if (word & 31) + off >= 32:
                raise ValueError("JMP relocation would overwrite condition bits")
            words[i] += off
    labels = {k: off + v for k, v in p["publicLabels"].items()}
    constants = {**document.get("publicSymbols", {}), **p.get("publicSymbols", {})}
    return Image(p["name"], off, tuple(words), labels, _default(p, off), constants)


def read(path, name=None, **placement):
    """Read SDK JSON or ask the official assembler to generate it."""
    path = Path(path)
    if path.suffix == ".json":
        data = path.read_bytes()
    else:
        data = subprocess.check_output([os.getenv("PIOASM", "pioasm"), "-v", "0",
                                        "-o", "json", path.resolve()])
    return convert(json.loads(data), name, **placement)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--program")
    parser.add_argument("--offset", type=int)
    parser.add_argument("--used", type=lambda s: int(s, 0), default=0)
    parser.add_argument("--divider", type=float)
    args = parser.parse_args()
    image = read(args.input, args.program, offset=args.offset, used=args.used)
    if args.divider is not None:
        image.config.set_clkdiv_int_frac(*sdk_divider(args.divider))
    print(json.dumps(dict(name=image.name, offset=image.offset, labels=image.labels,
                          constants=image.constants,
                          words=[f"{w:04x}" for w in image.words],
                          registers={k: f"{getattr(image.config, k):08x}"
                                     for k in ("clkdiv", "execctrl", "shiftctrl", "pinctrl")}),
                     indent=2))
