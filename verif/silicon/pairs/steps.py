"""Read-only tick observer for the measured compatibility mode."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT), str(ROOT / "public")]
import third_check as lock

SRC = "pins x y null reserved status isr osr".split()
DST = "pins x y null dirs pc isr exec".split()


def describe(m, s, f, e):
    w = e.instr
    op, h, a = w >> 13, w >> 5 & 7, w & 31
    kind = ("jmp", "wait", "in", "out", "pull" if h & 4 else "push",
            "mov", "irq", "set")[op]
    arg = cond = count = "-"
    n = a or 32
    jump = False
    if not e.evaluated:
        kind = "hold" if s.phase else "delay"
    elif op == 0:
        arg = ("always", "!x", "x--", "!y", "y--", "x!=y", "pin", "!osre")[h]
        jump = bool((True, not s.x, s.x, not s.y, s.y, s.x != s.y,
                     m.pins_now >> s.jmp_pin & 1, s.osr_cnt < s.pull_thresh)[h])
        cond = str(int(jump))
    elif op == 1:
        arg = ("gpio", "pin", "irq", "jmp")[h & 3] + str(h >> 2)
        cond = str(int(not e.stalled))
    elif op in (2, 3):
        arg = (SRC if op == 2 else DST)[h]
        jump = op == 3 and h == 5
        before, threshold = ((s.isr_cnt, s.push_thresh) if op == 2 else (s.osr_cnt, s.pull_thresh))
        delta = before + n - threshold
        count = ("below" if delta < 0 else "at" if delta == 0 else "past") + ("32" if n == 32 else "")
    elif op == 4:
        arg = "block" if h & 1 else "try"
        if h & 2:
            arg += ".if"
            cond = str(int(s.osr_cnt >= s.pull_thresh if h & 4 else s.isr_cnt >= s.push_thresh))
    elif op == 5:
        arg = ("pins", "x", "y", "res", "exec", "pc", "isr", "osr")[h] + "." + ("", "~", "rev", "?")[a >> 3] + SRC[a & 7]
        jump = h == 5
    elif op == 6:
        arg = ("set", "wait", "clear", "clear")[h & 3] + (".rel" if a & 16 else "")
    else:
        arg = DST[h]
    wrap = e.evaluated and not (jump or s.exec_valid or e.stalled) and s.pc == s.wrap_top
    ds = (w >> 8 & 31) if e.evaluated else 0
    side = s.sideset_count and (not s.side_en or ds & 16)
    flags = ''.join(c for c, flag in zip("SPRDXEWAU", (e.stalled, e.push, e.pop,
                    ds & ((1 << (5-s.sideset_count))-1), side, s.exec_valid and e.evaluated,
                    wrap, s.autopush, s.autopull)) if flag)
    fifo = ("0" if f.tx_empty else "F" if f.tx_full else "m") + ("0" if f.rx_empty else "F" if f.rx_full else "m")
    return "/".join((kind, arg, cond, count, fifo, flags or "-"))


class Observe:
    def __init__(self):
        self.prev = {}
        self.trace = []
        super().__init__()

    def step(self, pads_in=0, bus=None, mid=None):
        ans = super().step(pads_in, bus, mid)
        if bus and bus[:2] == ("w", lock.R.CTRL):
            for i in range(4):
                if bus[2] & (16 << i):
                    self.prev.pop(i, None)
        return ans

    def _eval(self, s, f, pins, irq, tick, enabled):
        e = super()._eval(s, f, pins, irq, tick, enabled)
        if tick and enabled and not s.forced:
            label = describe(self, s, f, e)
            if s.index in self.prev:
                self.pairs.add((self.prev[s.index], label))
            self.prev[s.index] = label
            if self.record and s.index == 0:
                self.trace.append(label)
        return e


def observer(model, pairs, record=False):
    cls = type("Observed", (Observe, model), {})
    cls.pairs = pairs
    cls.record = record
    return cls
