"""Which cases depend on how fast a weakly pulled wire moves?

The prediction lets a released wire follow its pull resistor at once. Here it
takes a number of clocks. Every case whose full-speed reading then changes must
belong to a program in public_pio.WEAK, which the comparison does not score
there. The stopped-clock part has microseconds between ticks, so it stays as it
is. Run from an empty folder:

    python slow_wires.py /tmp/pubcache 20 60 150"""
import io
import sys
import types
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import corpus
import public_pio
import verify


class Slow(verify.Bench):
    slow = False
    clocks_to_move = 0

    def wires(self):
        """What each pad should become, and which ones only a pull holds."""
        m = self.chip
        level = (m.pads_out & (m.pads_oe | 0xff00)) | (self.drain & m.pads_oe)
        return level & 0xffff, (self.drain & m.pads_oe) | (~self.drain & ~m.pads_oe & 0xff)

    def tick(self, bus=None):
        if not self.slow:
            return super().tick(bus)
        want, weak = self.wires()
        for p in range(16):
            bit = 1 << p
            if weak & bit and (want ^ self.level) & bit and self.age[p] < self.clocks_to_move:
                self.age[p] += 1
            else:
                self.age[p] = 0
                self.level = self.level & ~bit | want & bit
        self.clocks += 1
        return self.chip.step((self.level ^ self.inverted) & self.mask, bus)


def changed(programs, clocks):
    regs = Slow("public", None, verify.lock.Mimic)
    regs.clocks_to_move = clocks
    board = types.SimpleNamespace(mem32=regs, freq=lambda: 125000000, disable_irq=lambda: 0,
                                  enable_irq=lambda key: None)
    env = {"__name__": "offline"}
    with patch.dict(sys.modules, machine=board), patch("time.sleep_us", regs.settle, create=True):
        exec((corpus.HERE / "reader.py").read_text(), env)
    capture = env["capture"]

    def full_speed_only(c, stepped):
        regs.slow, regs.age, regs.level = not stepped, [0]*16, regs.wires()[0]
        return capture(c, stepped)

    env["capture"] = full_speed_only
    want, found = public_pio.expected(), []
    for key in want:
        i = key // 10
        if i not in programs:
            continue
        c = corpus.case(i, programs[i], key % 10)
        regs.current, regs.mask = c, c[9] | c[10]
        regs.inverted = c[10] if 93 <= i <= 96 else 0
        regs.drain = c[9] if i in (12, 13) else 0
        out = io.StringIO()
        with redirect_stdout(out):
            env["run"](c)
        if verify.projection(out.getvalue().splitlines()[0], "|" in want[key]) != want[key]:
            found.append(key)
    return found


if __name__ == "__main__":
    programs = corpus.assemble(Path(sys.argv[1]))
    for clocks in map(int, ["0"] + sys.argv[2:]):
        found = changed(programs, clocks)
        print(clocks, "clocks to move:", len(found), "cases change", found, flush=True)
        if (clocks == 0 and found) or {key // 10 for key in found} - set(public_pio.WEAK):
            sys.exit("a scored case depends on it")
    print("all in programs that are not scored at full speed")
