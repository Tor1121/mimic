# SPDX-License-Identifier: Apache-2.0
"""Check E2 watchdog recovery on the uncut core and distinguish E1 on the wire."""
import argparse
from collections import Counter
from hashlib import sha1, sha256
import json
from pathlib import Path
import subprocess
import sys

from extract import HERE, require
from release import RECORD

# SM0. A normal completion sets OE to 1 at PC 1. The handler sets it
# to 2 at PC 3. Each marker is followed by a different self-loop.
CTRL, DEBUG, IRQ, FORCE, PTR, DATA = 0, 2, 4, 5, 15, 16
DIV, PC, EXEC, PINS, EXT, STATE, LIMIT = 0x20, 0x23, 0x24, 0x25, 0x28, 0x2d, 0x2e
SET_OE, WAIT4, CLEAR4, WAIT1, NOP = 0xe080, 0xc024, 0xc044, 0x20c4, 0xa042
WD = 1 << 28


def identity(folder, name):
    def obj(kind, data):
        return sha1(f"{kind} {len(data)}\0".encode() + data).digest()

    files = sorted((folder / "src").iterdir())
    require(all(f.is_file() and not f.is_symlink() for f in files), "Unexpected src entry")
    data = b"".join(b"100644 " + f.name.encode() + b"\0" + obj("blob", f.read_bytes())
                    for f in files)
    actual = obj("tree", data).hex()
    expected = json.loads((HERE.parent / "identity.json").read_bytes())["variants"][name]["src"]
    require(actual == expected, f"Expected {name} source")
    return actual


class Tape:
    def __init__(self, measured, old):
        self.measured = measured
        self.old = old
        self.data = bytearray()
        self.oe = 0
        self.count = Counter()
        self.markers = {}
        self.write(0x6a, 64 if measured else 0)
        self.write(PINS, 2 << 26)

    def clock(self, flags=0, addr=0, value=0):
        self.data.extend(RECORD.pack(0, 0, flags, addr, value, 0, self.oe))

    def write(self, addr, value):
        self.clock(2, addr, value)
        if addr in (PINS, DIV, LIMIT, EXT, DATA):
            # Sequenced registers take three clocks per request.
            self.clock()
            self.clock()

    def read(self, addr, value):
        self.clock(12, addr, value)

    def trial(self, route, delay, exact, threshold, when, *, diagnostic=True):
        # threshold is the number of consecutive *failed* attempts needed.
        # Exact L fires on attempt L+1, LOG2=N fires on attempt (2**N)+1.
        # Legacy IRQ WAIT counts the raising instruction as failed attempt 1.
        paused = route == "paused"
        due = threshold - int(not paused and not self.measured)
        seen = None if when == "never" else due + dict(early=-1, last=0, late=1, off=0)[when]
        timeout = when in ("never", "late")
        self.count[(route, "exact" if exact else "log", when)] += 1

        # Previous machines are disabled. Restart and clear the sticky flags
        # before every launch. Do not rely on reset initialising program words.
        self.write(CTRL, 0x30)
        self.write(DEBUG, WD)
        self.write(IRQ, 0xff)
        self.write(EXEC, 0)
        self.clock()
        self.read(STATE, 0x2000)
        self.read(PC, 0)
        self.read(IRQ, 0)
        other = 64 if threshold == 9 else 0
        if other:
            self.write(FORCE, other)
            self.read(IRQ, other)
        self.read(DEBUG, 0)
        self.write(DIV, (128 if paused else 1) << 16)
        self.write(LIMIT, threshold - 1 if exact else 0)
        log = (threshold - 1).bit_length() - 1
        require(exact or 1 << log == threshold - 1, "Invalid power of two")
        policy = 1 << 30 if exact else log << 24
        self.write(EXT, policy | (3 << 17) | (int(when != "off") << 16))
        self.write(PTR, 0x300)
        words = [(NOP if paused else WAIT4) | delay << 8, SET_OE | 1, 2, SET_OE | 2, 4]
        if not paused and seen is not None:
            # Peer clears at tick seen-1. Both machines sample before the edge.
            require(2 <= seen <= 33, "Peer delay out of range")
            words.extend([NOP | (seen - 2) << 8, CLEAR4, 7])
        for w in words:
            self.write(DATA, w)

        # E1 keeps the pre-existing delay on timeout. E2 discards it.
        retained = delay if (not paused or self.measured) and (not timeout or self.old) else 0
        if paused:
            self.write(CTRL, 0x101)
            self.clock()
            self.write(CTRL, 0)
            self.read(PC, 1)
            self.read(STATE, 0x2000 | delay << 16)
            self.write(DIV, 1 << 16)
            self.write(EXEC, WAIT1)
            # Forced WAIT polls with SM0 disabled, beginning at k=1.
            for k in range(1, due + 1):
                if seen is not None and k == seen - 1:
                    self.write(FORCE, 16)
                else:
                    self.read(DEBUG, 0)
            self.read(DEBUG, WD if timeout else 0)
            self.read(PC, 3 if timeout else 1)
            if diagnostic:
                self.read(STATE, 0x2000 | retained << 16)
            else:
                self.clock()
            self.read(IRQ, other | (16 if when == "late" else 0))
            self.write(CTRL, 0x101)
            marker = retained
        else:
            self.write(EXEC + 16, 5)
            self.clock()
            self.write(CTRL, 0x101 if seen is None else 0x303)
            marker = (due if timeout else seen) + 1 + retained
        # A pre-edge PC and a post-edge enable on the same clock give
        # independent evidence of the first issue and its destination.
        location = len(self.data) // RECORD.size + marker
        self.markers[location] = (route, delay, exact, threshold, when)
        for tick in range(marker):
            if not paused and tick == 1:
                self.read(IRQ, other | 16)
            elif not paused and tick == seen:
                self.read(IRQ, other)
            else:
                self.read(DEBUG, WD if timeout and (paused or tick > due) else 0)
        self.oe = 2 if timeout else 1
        self.read(PC, 3 if timeout else 1)
        self.read(PC, 4 if timeout else 2)
        if not paused:
            self.read(IRQ, other | (16 if seen is None else 0))
        self.read(DEBUG, WD if timeout else 0)
        self.read(STATE, 0x2000)
        self.write(CTRL, 0)
        self.write(EXEC, SET_OE)
        self.oe = 0
        self.clock()


def sweep(measured, old):
    t = Tape(measured, old)
    for route in ("irq", "paused"):
        for delay in range(32):
            for exact in (True, False):
                t.trial(route, delay, exact, 1 if exact else 2, "never")
                for attempts in (5, 9):
                    for when in ("early", "last", "late", "never", "off"):
                        t.trial(route, delay, exact, attempts, when)
    require(len(t.markers) == sum(t.count.values()) == 1408, "Lost test")
    require(len(t.count) == 20, "Missing release condition")
    return t


def replay(chip, t, bad=None):
    executable = chip / "verif/replay/obj_dir/Vreplay_top"
    answer = subprocess.run([executable], input=t.data, stdout=subprocess.PIPE)
    if bad is None:
        expected = f"{len(t.data)//RECORD.size} clocks identical\n"
    else:
        i, have, want = bad
        expected = (f"clock {i}: the Verilog drives 0x0000 (enables 0x{have:02x}), "
                    f"the model drove 0x0000 (0x{want:02x})\n")
    require(answer.returncode == int(bad is not None) and answer.stdout == expected.encode(),
            f"{chip.name}: {answer.stdout!r}")


def sample_model(chip):
    """Secondary check with the E2 model. It never predicts a hardware answer."""
    sys.path.insert(0, str((chip / "sw").resolve()))
    from mimic.store import MimicStore
    digest = sha256()
    cases = clocks = 0
    for measured in (False, True):
        t = Tape(measured, False)
        for route in ("irq", "paused"):
            for delay in (0, 31):
                for exact in (True, False):
                    for when in ("early", "last", "late", "never", "off"):
                        t.trial(route, delay, exact, 5, when)
                        t.trial(route, delay, exact, 9, when)
        dut = MimicStore()
        for i, (pins, _, flag, addr, word, level, oe) in enumerate(RECORD.iter_unpack(t.data)):
            bus = ("w", addr, word) if flag == 2 else ("r", addr) if flag else None
            result = dut.step(pins, bus)
            if flag == 12:
                require(result == word, f"Model read at {i}, {result!r} vs {word}")
            require((dut.pads_out, dut.pads_oe) == (level, oe), f"Model pads at {i}")
        digest.update(t.data)
        cases += len(t.markers)
        clocks += len(t.data) // RECORD.size
    return dict(cases=cases, clocks=clocks, sha256=digest.hexdigest())


def run(top, save):
    chips = {v: top / v for v in ("c2", "e1", "e2")}
    trees = {k: identity(v, k) for k, v in chips.items()}
    if save:
        save.mkdir()
    tapes = {}
    for name, measured, old in [("off", False, False), ("e1", True, True), ("e2", True, False)]:
        t = sweep(measured, old)
        if save:
            (save / (name + ".bus")).write_bytes(t.data)
        for chip in (chips.values() if name == "off" else [chips[name]]):
            replay(chip, t)
        tapes[name] = dict(clocks=len(t.data)//RECORD.size, cases=len(t.markers),
                           sha256=sha256(t.data).hexdigest())
    # Cross-run both variants. The first delayed timeout changes one
    # marker edge. Exercise the disabled route independently too.
    controls = {}
    for route in ("irq", "paused"):
        case = (route, 1, True, 1, "never")
        a, b = Tape(True, True), Tape(True, False)
        for t in (a, b):
            t.trial(*case, diagnostic=False)
        i, = b.markers
        require(list(a.markers) == [i + 1], "Wrong separation")
        replay(chips["e1"], b, (i, 0, 2))
        replay(chips["e2"], a, (i, 2, 0))
        controls[route] = i
    return dict(src=trees, tapes=tapes, off_checked_on=list(chips),
                model_sample=sample_model(chips["e2"]),
                reciprocal_marker_failures=controls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("top", type=Path, help="staged c2, e1, e2 trees with compiled replay")
    parser.add_argument("--save", type=Path, help="fresh folder for the three accepted tapes")
    args = parser.parse_args()
    print(json.dumps(run(args.top, args.save), indent=2))
