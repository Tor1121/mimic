# SPDX-License-Identifier: Apache-2.0
"""Check a six-word shared image with the host absent, then read back its state."""
from argparse import ArgumentParser
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
from struct import Struct
import subprocess
from tempfile import TemporaryDirectory

from compare import HERE, LAB, observations, require

REC = Struct("<HHBBIHB3x")
CTRL, IRQ, PTR, DATA, COMPAT = 0, 4, 15, 16, 0x6a
EXECCTRL, PC, EXEC, PINCTRL = 0x21, 0x23, 0x24, 0x25
HOST_IDLE = 32


def sources():
    spec = json.loads((LAB / "identity.json").read_text())
    return {"main": "63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb", "a": spec["parent_src"],
            **{v: spec["variants"][v]["src"] for v in ("c2", "d2", "e1", "e2")}}


def tree(path):
    def key(kind, body):
        return sha1(f"{kind} {len(body)}\0".encode() + body).digest()
    files = sorted(path.iterdir())
    require(all(f.is_file() and not f.is_symlink() for f in files), "Unexpected source")
    entries = b"".join(b"100644 " + f.name.encode() + b"\0" + key("blob", f.read_bytes())
                       for f in files)
    return key("tree", entries).hex()


def compile_programs():
    original = (HERE / "shared.pio").read_text()
    images = {}
    with TemporaryDirectory() as scratch:
        path = Path(scratch) / "pair.pio"
        for dirs in (False, True):
            for kind, command, op in [("irqwait", "irq wait 4", 0xd824),
                                      ("wait", "wait 1 irq 4", 0x38c4),
                                      ("set", "irq 4", 0xd804)]:
                source = original.replace("irq wait 4 side", command + " side")
                if kind == "wait":
                    source = source.replace("irq clear 4", "irq 4")
                if dirs:
                    source = source.replace("set pins, 0", "set pindirs, 0")
                    source = source.replace(".side_set 1 opt", ".side_set 1 opt pindirs")
                path.write_text(source)
                doc = json.loads(subprocess.check_output(
                    [os.environ["PIOASM"], "-v", "0", "-o", "json", path]))
                prog, = doc["programs"]
                words = [int(item["hex"], 16) for item in prog["instructions"]]
                reference = [0xa442, 0xe080 if dirs else 0xe000,
                             0xc004 if kind == "wait" else 0xc044, 3, op, 5]
                require(words == reference and prog["sideset"] ==
                        dict(size=2, optional=True, pindirs=dirs), f"Different program {kind}")
                images[dirs, kind] = words
    return images


def after(tick, mode, plane, kind):
    """Expected PC0, PC1, IRQ bitmap, level and direction after tick. Start at t=-1."""
    late = kind == "wait" or (kind == "irqwait" and mode == "hold")
    pc0 = 0 if tick < 0 else 1 if tick < 5 else 2 if tick == 5 else 3
    pc1 = 4 if tick < (7 if late else 0) else 5
    flag = (tick == 6) if kind == "wait" else 0 <= tick < 6
    high = int(tick >= 0 and (late or tick < 5))
    level = 0 if plane == "dirs" else high
    direction = high if plane == "dirs" else int(plane == "driven")
    return pc0, pc1, 16 * int(flag), level, direction


def snapshot(sample):
    a, b, irq, level, oe = sample
    return a << 28 | b << 24 | irq << 16 | oe << 8 | level


class Tape:
    def __init__(self, mode):
        self.mode = mode
        self.rows = []
        self.level = self.oe = 0
        if mode == "retire":
            self.write(COMPAT, 64)
        else:
            # Preserve identical launch timing without touching a new register.
            for _ in range(3):
                self.clock()

    def clock(self, flags=0, addr=0, value=0):
        self.rows.append(REC.pack(0, 0, flags, addr, value, self.level, self.oe))

    def write(self, addr, value):
        self.clock(2, addr, value)
        # The configuration and instruction-memory write sequencer needs
        # two more clocks. Use the same spacing for ordinary setup writes.
        self.clock()
        self.clock()

    def force(self, word, *, dirs=False):
        self.clock(2, EXEC, word)
        if dirs:
            self.oe = word & 1
        else:
            self.level = word & 1
        self.clock()
        self.clock()

    def launch(self, images, plane, kind, read=None):
        dirs = plane == "dirs"
        self.write(CTRL, 0)
        self.write(CTRL, 0x30)
        self.write(IRQ, 0xff)
        self.write(PINCTRL, (1 << 26) | (2 << 20))
        self.write(PINCTRL + 16, (2 << 29) | (2 << 26) | (2 << 20))
        self.write(EXECCTRL + 16, 0x4001f000 | (int(dirs) << 29))
        self.force(0xe000)
        self.force(0xe081 if plane == "driven" else 0xe080, dirs=True)
        self.write(PTR, 0x300)
        for w in images[dirs, kind]:
            self.write(DATA, w)
        self.write(EXEC, 0)
        self.write(EXEC + 16, 4)
        self.clock(2, CTRL, 0x303)
        start = len(self.rows)
        for t in range(HOST_IDLE):
            before = after(t-1, self.mode, plane, kind)
            require(before[3:] == (self.level, self.oe), "Launch boundary")
            self.level, self.oe = after(t, self.mode, plane, kind)[3:]
            if read is None:
                self.clock()
            else:
                self.clock(12, (PC, PC+16, IRQ)[read], before[read])
        return start

    def data(self):
        return b"".join(self.rows)


def trials(images, mode, raw, save):
    silent = Tape(mode)
    start = silent.launch(images, "driven", "irqwait")
    require(all(not REC.unpack(r)[2] for r in silent.rows[start:]), "Host active")
    checks = Tape(mode)
    snapshots = {}
    for plane in ("levels", "dirs", "driven"):
        for kind in ("wait", "set", "irqwait"):
            for read in (None, 0, 1, 2):
                checks.launch(images, plane, kind, read)
            if plane != "driven":
                name = f"{plane}-{kind}-auto"
                expected = snapshot(after(HOST_IDLE-1, mode, plane, kind))
                snapshots[name] = f"{expected:08x}"
                miss = mode == "hold" and kind == "irqwait"
                require((raw[name] != expected) == miss, f"Unexplained D3Y result {name}")
    if save:
        (save / (mode + ".bus")).write_bytes(silent.data())
        (save / (mode + "-checks.bus")).write_bytes(checks.data())
    return silent, checks, start, snapshots


def replay(binary, payload, failed=None):
    result = subprocess.run([binary], input=payload, stdout=subprocess.PIPE)
    if failed is None:
        text = f"{len(payload)//REC.size} clocks identical\n"
    else:
        i, bit = failed
        text = (f"clock {i}: the Verilog drives 0x{bit:04x} (enables 0x01), "
                f"the model drove 0x{1-bit:04x} (0x01)\n")
    require(result.returncode == int(failed is not None) and result.stdout == text.encode(),
            f"{binary}: {result.stdout!r}")


def run(top, save):
    if save:
        save.mkdir()
    raw = observations()
    images = compile_programs()
    variants = sources()
    result = {}
    for mode in ("hold", "retire"):
        silent, checks, start, snapshots = trials(images, mode, raw, save)
        negative = silent.rows.copy()
        bad = start + 5
        bit = int(mode == "hold")
        negative[bad] = REC.pack(0, 0, 0, 0, 0, 1-bit, 1)
        chips = variants if mode == "hold" else ("e1", "e2")
        for name in chips:
            chip = top / name
            require(tree(chip / "src") == variants[name], f"Wrong {name} source")
            sim = chip / "verif/replay/obj_dir/Vreplay_top"
            replay(sim, silent.data())
            replay(sim, checks.data())
            replay(sim, b"".join(negative), (bad, bit))
        signals = list(zip(*(after(t, mode, "driven", "irqwait") for t in range(12)), strict=True))
        traces = {name: list(row) for name, row in zip(("pc0", "pc1", "irq", "out", "oe"),
                                                     signals, strict=True)}
        result[mode] = dict(cores=list(chips), launch=start, rejected_clock=bad,
                            silent_clocks=len(silent.rows), check_clocks=len(checks.rows),
                            silent_sha256=sha256(silent.data()).hexdigest(),
                            checks_sha256=sha256(checks.data()).hexdigest(),
                            snapshots=snapshots, first_twelve=traces)
    return dict(src=variants, after_launch=HOST_IDLE, launches_per_check_tape=36, result=result)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("top", type=Path, help="staged main/a/c2/d2/e1/e2 trees")
    parser.add_argument("--save", type=Path, help="save verified stimuli in a fresh folder")
    args = parser.parse_args()
    print(json.dumps(run(args.top.resolve(), args.save), indent=2))
