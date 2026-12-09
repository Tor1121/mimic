"""How long a program can take from one instruction to another, worked out
from the program and not from a run of it.

A machine runs one instruction in every tick and then waits the
instruction's delay. So the time between two instructions is the sum, along
the way taken, of 1 + delay; what has to be found is every way there is.
`span` walks them all:

    from mimic.asm import assemble
    from mimic.paths import span
    p = assemble(open("examples/usb_device.pio").read())["usb_in"]
    span(p, p.labels["bits"] + 2, p.labels["head"])     # -> least 8, most 8, one way

It follows X and Y where a `set` or a `mov` from a known value fixed them,
so that a loop counted by `jmp x--` is walked its true number of times. A
jump on something the program cannot know beforehand (a pin, a register
loaded from data, an empty shift register) is taken both ways.

What it does not decide, it says:

- An instruction that may have to wait (WAIT, a blocking PUSH or PULL, an IN
  or OUT that pushes or pulls by itself, IRQ with wait) counts as one tick
  if it lies on a way to the target, and is listed in `waits`: the bound
  holds if those do not wait, and why they do not is for the reader of the
  program to say. With `stop_at_waits` a way that comes to one ends there
  instead ("the machine has gone back to waiting for something else").
- A loop the walk cannot count (its counter came from data) makes the
  answer `most = None`, with the loop's addresses in `loops`.
- `mov pc`, `out pc`, `mov exec` and `out exec` are refused.

The bound is in ticks of the machine. A tick is CLKDIV clocks.
`sw/tests/test_paths.py` holds the bounds for the USB device's answers
against every answer the model gives in the demonstration.
"""
from dataclasses import dataclass, field

from . import isa

M32 = 0xFFFFFFFF


class Unsupported(Exception):
    pass


@dataclass
class Span:
    least: int = None           # ticks from the first instruction's tick to the target's; None: no way there
    most: int = None            # None with ways > 0: not bounded (see loops)
    ways: int = 0               # ways that reach the target
    left: int = 0               # ways that end elsewhere (at a wait, with stop_at_waits)
    waits: set = field(default_factory=set)     # addresses of instructions that may wait, on ways to the target
    loops: set = field(default_factory=set)     # addresses on loops the walk could not count
    times: set = field(default_factory=set)     # every time found

    def __str__(self):
        if not self.ways:
            return "no way there"
        most = "not bounded" if self.most is None else str(self.most)
        return "least %d, most %s ticks (%d way%s%s)" % (
            self.least, most, self.ways, "" if self.ways == 1 else "s",
            ", may wait at %s" % sorted(self.waits) if self.waits else "")


def _delay(prog, instr):
    return ((instr >> 8) & 31) & ((1 << (5 - prog.sideset_size)) - 1)


def _may_wait(instr, autopush, autopull):
    op, arg = instr >> 13, instr & 0xFF
    if op == isa.OP_WAIT:
        return True
    if op == isa.OP_PUSHPULL:
        return bool(arg & 0x20)                       # the block bit
    if op == isa.OP_IN:
        return autopush
    if op == isa.OP_OUT:
        return autopull
    if op == isa.OP_IRQ:
        return bool(arg & 0x20) and not arg & 0x40    # wait, and not a clear
    return False


def _value(src, op, x, y):
    """A MOV's result where it can be known: (known, value)."""
    v = {isa.MOV_SRC_NAMES.index("x"): x, isa.MOV_SRC_NAMES.index("y"): y,
         isa.MOV_SRC_NAMES.index("null"): 0}.get(src, None)
    if v is None:
        return None
    if op == 1:
        return ~v & M32
    if op == 2:
        return isa.bitrev32(v)
    return v


def _steps(prog, pc, x, y, wrap_target, wrap):
    """The states an instruction can leave behind: [(pc, x, y)]. X and Y are
    numbers or None (not known)."""
    instr = prog.instructions[pc]
    op, arg = instr >> 13, instr & 0xFF
    hi, lo = arg >> 5, arg & 31
    on = wrap_target if pc == wrap else (pc + 1) % 32
    if op == isa.OP_JMP:
        if hi == 0:
            return [(lo, x, y)]
        if hi in (1, 3):                              # !x, !y
            v = x if hi == 1 else y
            if v is None:
                return [(lo, x, y), (on, x, y)]
            return [(lo if v == 0 else on, x, y)]
        if hi in (2, 4):                              # x--, y--
            v = x if hi == 2 else y
            if v is None:
                return [(lo, x, y), (on, x, y)]
            after = (v - 1) & M32
            nx, ny = (after, y) if hi == 2 else (x, after)
            return [(lo if v != 0 else on, nx, ny)]
        if hi == 5 and x is not None and y is not None:
            return [(lo if x != y else on, x, y)]
        return [(lo, x, y), (on, x, y)]               # x!=y not known, pin, !osre
    if op == isa.OP_SET:
        if hi == isa.SET_X:
            x = lo
        elif hi == isa.SET_Y:
            y = lo
    elif op == isa.OP_MOV:
        dst, mop, src = hi, (arg >> 3) & 3, arg & 7
        name = isa.MOV_DST_NAMES[dst]
        if name in ("pc", "exec"):
            raise Unsupported("`mov %s` at %d: where it goes is decided by data" % (name, pc))
        if name == "x":
            x = _value(src, mop, x, y)
        elif name == "y":
            y = _value(src, mop, x, y)
    elif op == isa.OP_OUT:
        name = isa.OUT_DST_NAMES[hi]
        if name in ("pc", "exec"):
            raise Unsupported("`out %s` at %d: where it goes is decided by data" % (name, pc))
        if name == "x":
            x = None
        elif name == "y":
            y = None
    return [(on, x, y)]


def span(prog, start, to, x=None, y=None, wrap=None, autopush=False, autopull=False, stop_at_waits=True):
    """Ticks from the tick in which the instruction at `start` runs to the
    tick in which the instruction at `to` next runs, over every way through
    the program. `x`, `y`: their values at `start`, if known. `wrap`:
    (wrap_target, wrap), by default the program's own."""
    wrap_target, wrap_top = wrap if wrap is not None else (prog.wrap_target, prog.wrap)
    r = Span()
    there, gone = "there", "gone"
    first = (start, x, y)

    # every state the machine can be in on the way, and where each leads
    leads, todo = {}, [first]
    while todo:
        s = todo.pop()
        if s in leads:
            continue
        if len(leads) > 100_000:
            raise Unsupported("more states than this walk will follow")
        pc, sx, sy = s
        dt = 1 + _delay(prog, prog.instructions[pc])
        outs = []
        for npc, nx, ny in _steps(prog, pc, sx, sy, wrap_target, wrap_top):
            if npc == to:
                outs.append((there, dt))
            elif stop_at_waits and _may_wait(prog.instructions[npc], autopush, autopull):
                outs.append((gone, dt))
            else:
                outs.append(((npc, nx, ny), dt))
                todo.append((npc, nx, ny))
        leads[s] = outs

    # the states from which the target can still be reached
    back = {}
    for s, outs in leads.items():
        for n, _ in outs:
            back.setdefault(n, set()).add(s)
    on_way, todo = set(), [there]
    while todo:
        for s in back.get(todo.pop(), ()):
            if s not in on_way:
                on_way.add(s)
                todo.append(s)
    r.left = sum(1 for outs in leads.values() for n, _ in outs if n == gone)
    if first not in on_way:
        return r
    r.waits = {s[0] for s in on_way if s != first and _may_wait(prog.instructions[s[0]], autopush, autopull)}

    # a loop among them: the time is not bounded
    state, order = {}, []

    def visit(s):
        stack = [(s, iter(leads[s]))]
        state[s] = 1
        while stack:
            node, it = stack[-1]
            for n, _ in it:
                if n in on_way:
                    if state.get(n) == 1:
                        r.loops |= {q[0] for q, _ in stack[[q for q, _ in stack].index(n):]}
                    elif n not in state:
                        state[n] = 1
                        stack.append((n, iter(leads[n])))
                        break
            else:
                state[node] = 2
                order.append(node)
                stack.pop()
    visit(first)

    if r.loops:                                  # the shortest way still exists
        dist, todo = {first: 0}, [first]
        best = None
        while todo:
            s = todo.pop(0)
            for n, dt in leads[s]:
                d = dist[s] + dt
                if n == there:
                    best = d if best is None else min(best, d)
                    r.ways += 1
                elif n in on_way and (n not in dist or d < dist[n]):
                    dist[n] = d
                    todo.append(n)
        r.least, r.most, r.times = best, None, {best}
        return r

    times, count = {}, {}                        # from each state: every time to the target, and how many ways
    for s in order:                              # (the states it leads to come first)
        ts, c = set(), 0
        for n, dt in leads[s]:
            if n == there:
                ts.add(dt)
                c += 1
            elif n in on_way:
                ts |= {dt + v for v in times[n]}
                c += count[n]
        times[s], count[s] = ts, c
    r.times, r.ways = times[first], count[first]
    r.least, r.most = min(r.times), max(r.times)
    return r


def measured(log, sm, start, to):
    """The same distance as it was in a run: `log` holds, for every clock,
    the address each machine ran an instruction from in that clock or None
    (see `Recorder`). Returns the clocks from each run of `start` to the next
    run of `to`, for the runs of `start` after which `to` came before
    `start` came again."""
    out, since = [], None
    for k, row in enumerate(log):
        pc = row[sm]
        if pc is None:
            continue
        if pc == to and since is not None:
            out.append(k - since)
            since = None
        if pc == start:
            since = k
    return out


class Recorder:
    """Wraps a model's `step` to write down which instruction each machine
    ran in each clock (an instruction that waits is written down once, in
    the clock in which it got through)."""

    def __init__(self, model):
        self.log = []
        self._model, self._step = model, model.step
        model.step = self.step

    def step(self, *args, **kwargs):
        before = [(s.pc, s.exec_valid) for s in self._model.sm]
        r = self._step(*args, **kwargs)
        self.log.append(tuple(
            before[i][0] if e is not None and e.evaluated and not e.stalled and not before[i][1] else None
            for i, e in enumerate(self._model.last)))
        return r
