"""The whole board test without the board, for one run of one program.

    python3 rehearse.py DIR NUMBER RUN [--rise NS] [--drift PPM]

The chip is the model at 48 MHz, loaded with the bytes of DIR/NN.load. The requests are the words of
DIR/NN.R.play, played as the Pico's PIO machine plays them. A wire that is only let go rises after --rise ns.
The wires are packed as the second PIO machine packs them, and `changes` of requester.py reads them
in MicroPython if there is one. The result is DIR/NN.R.rec, for plan.py judge. Not covered: the PIO machines and
DMA themselves, and that the first one pulls low 8 ns later than it pushes high.
"""
import argparse
from array import array
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "sw"))
from mimic.sim import Sim  # noqa: E402

TICK = 8
READ = """
import sys, struct
sys.path.insert(0, %r)
from array import array
import requester
found = array("I", bytes(4 * requester.CHANGES))
times = []
with open(%r, "rb") as f:
    while True:
        head = f.read(8)
        if not head:
            break
        pins, count = struct.unpack("<II", head)
        n = requester.changes(array("I", f.read(4 * count)), count, pins, found, len(found))
        times.append(requester.rise(found, n, len(times)))
open(%r, "w").write(" ".join(str(t) for t in times))
with open(%r, "rb") as f, open(%r, "wb") as g:
    for _ in range(40):
        pins, count = struct.unpack("<II", f.read(8))
        words = array("I", f.read(4 * count))
        n = requester.changes(words, count, pins, found, len(found))
        g.write(struct.pack("<I", n))
        for i in range(n):
            g.write(struct.pack("<I", found[i]))
"""


class Wires:
    """Four wires with pull-ups between the Pico and the chip. Times in ns."""

    def __init__(self, rise, clock):
        self.rise, self.clock = rise, clock
        self.k = 0
        self.level = 0xF
        self.pico = self.chip = 0               # who pulls what low
        self.rising = [None] * 4
        self.plan, self.log, self.sim = [], [], None

    def pulled(self, at, pico, chip, push=0):
        before, self.pico, self.chip = self.pico | self.chip, pico, chip
        if push & chip:
            raise RuntimeError("the Pico pushes a wire that the chip pulls")
        for w in range(4):
            bit = 1 << w
            if (pico | chip) & bit:
                self.rising[w] = None
                if self.level & bit:
                    self.level &= ~bit
                    self.log.append((at, self.level))
            elif before & bit:
                self.rising[w] = at + (0 if push & bit else self.rise)

    def rises(self, now):
        for at, w in sorted((at, w) for w, at in enumerate(self.rising) if at is not None and at <= now):
            self.level |= 1 << w
            self.rising[w] = None
            self.log.append((at, self.level))

    def pads(self):
        now = self.k * self.clock
        self.k += 1
        while self.plan and self.plan[-1][0] <= now:
            at, mask, push = self.plan.pop()
            self.rises(at)
            self.pulled(at, mask, self.chip, push)
        self.rises(now)
        if self.sim.out:
            low = self.sim.oe[-1] & ~self.sim.out[-1] & 0xF
            if low != self.chip:
                self.pulled(now, self.pico, low)
        return self.level | 0xFFF0


def pack(log, level, start, count, pins):
    """What the listening machine puts into memory: a sample every 8 ns, the first one lowest."""
    full, per = (1 << pins) - 1, 32 // pins
    edges = [((at - start) // TICK + 1, new & full) for at, new in log] + [(count * per, 0)]
    value, at, out = level & full, 0, 0
    big = 0
    for until, new in edges:
        until = min(int(until), count * per)
        n = until - at
        if n > 0:
            ones = ((1 << n * pins) - 1) // full * value if value else 0
            big |= ones << at * pins
            at = until
        value = new
    return big.to_bytes(4 * count, "little")


def rehearse(folder, number, run, rise, drift):
    wires = Wires(rise, 1000 / 48)
    sim = wires.sim = Sim(pads=wires.pads, spi=True)
    tick = TICK * (1 + drift / 1e6)
    words = array("I", (folder / f"{number:02}.{run}.play").read_bytes())
    pins, at = words[0], 1

    def exchange(request, count, g):
        start = t = wires.k * wires.clock
        events = []
        for word in request:
            levels, drive = word & 15, word >> 4 & 15
            events.append((t, drive & ~levels, drive & levels))
            t += ((word >> 8) + 4) * tick
        wires.plan, wires.log, first = events[::-1], [], wires.level
        sim.run(int(count * (32 // pins) * tick / wires.clock) + 2)
        del sim.out[:-1], sim.oe[:-1], sim.inp[:-1], sim.pc[:-1]
        g.write(struct.pack("<II", pins, count))
        g.write(pack([((a - start) / (tick / TICK) + start, v) for a, v in wires.log], first, start, count, pins))

    base = str(folder / f"{number:02}.{run}")
    slow, raw = Path(base + ".slow"), Path(base + ".raw")
    with slow.open("wb") as g:                          # before the chip is loaded
        for wire in range(pins):
            one = [246 << 8 | 1 << wire + 4 | 0xF & ~(1 << wire), 996 << 8 | 0xF & ~(1 << wire)]
            exchange([996 << 8 | 0xF, *one * 8], 12000 * pins // 32, g)
    with (folder / f"{number:02}.load").open("rb") as f:
        for part in range(1 if run == 1 else 2):        # a later run is loaded over an earlier one
            for _ in range(struct.unpack("<I", f.read(4))[0]):
                sim.spi.xfer(f.read(struct.unpack("<H", f.read(2))[0]))
                sim.run(20)
    with raw.open("wb") as g:
        for _ in range(40):
            n, count = words[at:at + 2]
            exchange(words[at + 2:at + 2 + n], count, g)
            at += 2 + n
    python = ["micropython", "-X", "heapsize=4M"] if shutil.which("micropython") else [sys.executable]
    subprocess.run([*python, "-c", READ % (
        str(HERE), str(slow), str(folder / f"{number:02}.rise"), str(raw), base + ".rec")], check=True)
    slow.unlink()
    raw.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("number", type=int)
    parser.add_argument("run", type=int)
    parser.add_argument("--rise", type=float, default=0)
    parser.add_argument("--drift", type=float, default=0)
    a = parser.parse_args()
    rehearse(a.folder, a.number, a.run, a.rise, a.drift)
