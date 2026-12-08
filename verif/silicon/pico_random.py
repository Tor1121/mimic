#!/usr/bin/env python3
"""Random programs on a real RP2040, compared with the model.

The emulator the model is checked against (rp2040js) was once wrong in the
same way as the model, and only a real chip showed it. So this asks the
real chip directly, about many small random programs.

    python3 verif/silicon/pico_random.py make [--seed 1] [--n 300]
        writes verif/silicon/random/batch_NN.py: MicroPython scripts, each
        with some twenty programs and, for each, what the model says the
        chip will hold at the end. (They are in the repository already.)

    python3 verif/silicon/pico_random.py run COM9        (or /dev/ttyACM0)
        runs every batch on the Pico through mpremote, with nothing wired,
        and prints where the chip and the model differ. The whole output
        is also written to verif/silicon/random/results.txt.

    python3 verif/silicon/pico_random.py check
        without a Pico: assembles the MicroPython text of every program by
        the encodings of MicroPython's rp2 module (written out in this file
        from its source) and compares the words with this project's
        assembler. It shows that the two texts of a program say the same
        thing, not what a chip does with them.

    python3 verif/silicon/pico_random.py rehearse
        runs the batches' own runner with the model in the Pico's place:
        every program must come out the same. A rehearsal of the script,
        not a test of the chip.

A program here is straight-line code that ends in a jump to itself, with
jumps only forwards, so it always comes to rest: at its end, or waiting for
data, for room, or for a pin that never changes. Nothing depends on how
fast the board's Python is. What is compared, once it rests: every word it
pushed (the RX FIFO is emptied as it fills), then ISR, X, Y and OSR, and
how many words are left in the TX FIFO.

Used: JMP with every condition, WAIT on a pin, IN, OUT (to X, Y, NULL,
ISR), PUSH and PULL in all four forms, MOV with invert and reverse, SET of
X and Y, delays, autopush and autopull at several thresholds, both shift
directions. Not used: anything that drives a pin, OUT or MOV to PC or EXEC,
IRQ, side-set. One pin is read, GPIO 15, held by its internal pull.
"""
import pathlib
import random
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "random"
ROOT = HERE.parents[1]
PIN = 15
PER_BATCH = 20


# ---- random programs --------------------------------------------------------------------
def make_case(rng):
    n = rng.randrange(3, 14)
    autopush, autopull = rng.random() < 0.35, rng.random() < 0.35
    ops = []
    for k in range(n):
        later = list(range(k + 1, n + 1))                       # n is the halt at the end
        kind = rng.choices(["jmp", "wait", "in", "out", "push", "pull", "mov", "set"],
                           [14, 4, 20, 18, 9, 9, 18, 8])[0]
        if kind == "jmp":
            conds = [None, "!x", "x--", "!y", "y--", "x!=y", "pin"] + ([] if autopull else ["!osre"])
            op = ("jmp", rng.choice(conds), rng.choice(later))
        elif kind == "wait":
            op = ("wait", rng.randrange(2), rng.choice(["gpio", "pin"]))
        elif kind == "in":
            srcs = ["pins", "x", "y", "null", "isr"] + ([] if autopull else ["osr"])
            src = rng.choice(srcs)
            op = ("in", src, 1 if src == "pins" else rng.choice([1, 3, 8, 16, 31, 32, rng.randrange(1, 33)]))
        elif kind == "out":
            op = ("out", rng.choice(["x", "y", "null", "isr"]), rng.choice([1, 4, 8, 16, 32, rng.randrange(1, 33)]))
        elif kind == "push":
            op = ("push", rng.random() < 0.3, rng.random() < 0.5)
        elif kind == "pull":
            op = ("pull", rng.random() < 0.3, rng.random() < 0.5)
        elif kind == "mov":
            srcs = ["x", "y", "null", "isr"] + ([] if autopull else ["osr"])
            op = ("mov", rng.choice(["x", "y", "isr", "osr"]), rng.choice([None, None, "~", "::"]), rng.choice(srcs))
        else:
            op = ("set", rng.choice(["x", "y"]), rng.randrange(32))
        ops.append((op, rng.choice([0, 0, 0, 1, 3])))
    words = [rng.choice([0, 0xFFFFFFFF, 0xA5A5A5A5, 0x80000001, rng.getrandbits(32), rng.getrandbits(32)])
             for _ in range(rng.randrange(5))]
    return {"ops": ops, "autopush": autopush, "push_thresh": rng.choice([32, 32, 8, 16, 5, 1, 31]),
            "autopull": autopull, "pull_thresh": rng.choice([32, 32, 8, 16, 5, 1, 31]),
            "in_right": rng.random() < 0.5, "out_right": rng.random() < 0.5,
            "level": rng.randrange(2), "x": rng.randrange(32), "y": rng.randrange(32), "tx": words}


def label(k, n):
    return "done" if k == n else "l%d" % k


def pioasm_text(case):
    """The program as this project's assembler (and pioasm) reads it."""
    ops, n = case["ops"], len(case["ops"])
    targets = {op[2] for op, _ in ops if op[0] == "jmp"}
    lines = [".program rnd"]
    for k, (op, delay) in enumerate(ops):
        if k in targets:
            lines.append("l%d:" % k)
        kind = op[0]
        if kind == "jmp":
            text = "jmp %s%s" % (op[1] + " " if op[1] else "", label(op[2], n))
        elif kind == "wait":
            text = "wait %d %s %d" % (op[1], op[2], PIN if op[2] == "gpio" else 0)
        elif kind in ("in", "out"):
            text = "%s %s, %d" % (kind, op[1], op[2])
        elif kind == "push":
            text = "push %s%s" % ("iffull " if op[1] else "", "block" if op[2] else "noblock")
        elif kind == "pull":
            text = "pull %s%s" % ("ifempty " if op[1] else "", "block" if op[2] else "noblock")
        elif kind == "mov":
            text = "mov %s, %s%s" % (op[1], op[2] or "", op[3])
        else:
            text = "set %s, %d" % (op[1], op[2])
        lines.append("    " + text + (" [%d]" % delay if delay else ""))
    lines += ["done:", "    jmp done"]
    return "\n".join(lines)


def upy_text(case, name):
    """The same program as MicroPython's rp2 module reads it."""
    ops, n = case["ops"], len(case["ops"])
    targets = {op[2] for op, _ in ops if op[0] == "jmp"}
    args = ["autopush=%s" % case["autopush"], "push_thresh=%d" % case["push_thresh"],
            "autopull=%s" % case["autopull"], "pull_thresh=%d" % case["pull_thresh"],
            "in_shiftdir=%d" % int(case["in_right"]), "out_shiftdir=%d" % int(case["out_right"])]
    lines = ["@rp2.asm_pio(%s)" % ", ".join(args), "def %s():" % name]
    cond = {"!x": "not_x", "x--": "x_dec", "!y": "not_y", "y--": "y_dec", "x!=y": "x_not_y", "pin": "pin",
            "!osre": "not_osre"}
    for k, (op, delay) in enumerate(ops):
        if k in targets:
            lines.append('    label("l%d")' % k)
        kind = op[0]
        if kind == "jmp":
            text = 'jmp(%s"%s")' % (cond[op[1]] + ", " if op[1] else "", label(op[2], n))
        elif kind == "wait":
            text = "wait(%d, %s, %d)" % (op[1], op[2], PIN if op[2] == "gpio" else 0)
        elif kind == "in":
            text = "in_(%s, %d)" % (op[1], op[2])
        elif kind == "out":
            text = "out(%s, %d)" % (op[1], op[2])
        elif kind in ("push", "pull"):
            flags = (["iffull" if kind == "push" else "ifempty"] if op[1] else []) + ([] if op[2] else ["noblock"])
            text = "%s(%s)" % (kind, ", ".join(flags))
        elif kind == "mov":
            src = {"~": "invert(%s)", "::": "reverse(%s)", None: "%s"}[op[2]] % op[3]
            text = "mov(%s, %s)" % (op[1], src)
        else:
            text = "set(%s, %d)" % (op[1], op[2])
        lines.append("    " + text + ("[%d]" % delay if delay else ""))
    lines += ['    label("done")', '    jmp("done")']
    return "\n".join(lines)


# ---- what the model says ----------------------------------------------------------------
def expected(case):
    sys.path.insert(0, str(ROOT / "sw"))
    from mimic import isa
    from mimic.asm import assemble_one
    from mimic.host import SMConfig
    from mimic.sim import Sim
    b = Sim()
    b.pads_in = case["level"] << PIN
    h = b.host
    prog = assemble_one(pioasm_text(case))
    h.load_program(prog, 0)
    c = SMConfig.for_program(prog)
    c.set_in_pins(PIN).set_jmp_pin(PIN)
    c.set_in_shift(case["in_right"], case["autopush"], case["push_thresh"])
    c.set_out_shift(case["out_right"], case["autopull"], case["pull_thresh"])
    h.sm_init(0, c)

    def do(instr):
        h.sm_exec(0, instr)
        b.run(3)
    do(isa.encode_set(isa.SET_X, case["x"]))
    do(isa.encode_set(isa.SET_Y, case["y"]))
    do(isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_NULL))
    do(isa.encode_mov(isa.MOVD_OSR, 0, isa.SRC_NULL))
    do(isa.encode_out(isa.OUT_NULL, 32))
    for w in case["tx"]:
        h.put(0, w)
    h.set_enabled(1)
    b.run(600)
    rx = []
    while h.rx_level(0) and len(rx) < 40:
        rx.append(h.get(0))
        b.run(200)
    h.set_enabled(1, False)
    b.run(3)
    out = {"rx": rx, "tx_left": h.tx_level(0)}
    for name, instr in (("isr", None), ("x", isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_X)),
                        ("y", isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_Y)),
                        ("osr", isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_OSR))):
        if instr is not None:
            do(instr)
        do(isa.encode_push(False, False))
        out[name] = h.get(0) if h.rx_level(0) else None
    return out, prog, c


# ---- the scripts for the Pico -----------------------------------------------------------
RUNNER = '''# Made by verif/silicon/pico_random.py: do not edit. Run with
#     mpremote run verif/silicon/random/%(name)s.py
# or all batches with    python3 verif/silicon/pico_random.py run <port>
import sys
import time

import rp2
from machine import Pin

ON_A_PICO = sys.implementation.name == "micropython"
CASES = []


def one(k, prog, level, x0, y0, tx, want, text):
    pin = Pin(%(pin)d, Pin.IN, Pin.PULL_UP if level else Pin.PULL_DOWN)
    time.sleep_ms(2)
    sm = rp2.StateMachine(0, prog, freq=1000000, in_base=pin, jmp_pin=pin)
    for init in ("set(x, %%d)" %% x0, "set(y, %%d)" %% y0, "mov(isr, null)", "mov(osr, null)", "out(null, 32)"):
        sm.exec(init)
    for word in tx:
        sm.put(word)
    sm.active(1)
    time.sleep_ms(3)
    rx = []
    while sm.rx_fifo() and len(rx) < 40:
        rx.append(sm.get())
        time.sleep_ms(1)
    sm.active(0)
    got = {"rx": rx, "tx_left": sm.tx_fifo()}
    for name, read in (("isr", None), ("x", "mov(isr, x)"), ("y", "mov(isr, y)"), ("osr", "mov(isr, osr)")):
        if read:
            sm.exec(read)
        sm.exec("push(noblock)")
        got[name] = sm.get() if sm.rx_fifo() else None
    rp2.PIO(0).remove_program(prog)                # or the chip's 32 words of program memory fill up
    bad = [key for key in ("rx", "isr", "x", "y", "osr", "tx_left") if got[key] != want[key]]
    if not bad:
        print("same %%d" %% k)
        return 0
    for key in bad:
        print("DIFFERENT %%d %%s chip=%%r model=%%r" %% (k, key, got[key], want[key]))
    print("   case %%d: pin %%d, x %%d, y %%d, tx %%r" %% (k, level, x0, y0, tx))
    for line in text.split("|"):
        print("      " + line)
    return 1

'''


def batch_text(name, cases, first):
    parts = [RUNNER % {"name": name, "pin": PIN}]
    for j, case in enumerate(cases):
        k = first + j
        want, prog, cfg = expected(case)
        settings = "autopush %d at %d, autopull %d at %d, in shifts %s, out shifts %s" % (
            case["autopush"], case["push_thresh"], case["autopull"], case["pull_thresh"],
            "right" if case["in_right"] else "left", "right" if case["out_right"] else "left")
        text = "|".join([settings] + pioasm_text(case).split("\n")[1:])
        parts.append("\n" + upy_text(case, "p%d" % k) + "\n")
        parts.append("\nCASES.append((%d, p%d, %d, %d, %d, %r, %r, %r))\n"
                     % (k, k, case["level"], case["x"], case["y"], case["tx"], want, text))
    parts.append('''

if ON_A_PICO:
    different = sum(one(*case) for case in CASES)
    print("batch %s: %%d programs, %%d different" %% (len(CASES), different))
''' % name)
    return "".join(parts)


def cmd_make(seed, n):
    rng = random.Random(seed)
    cases = [make_case(rng) for _ in range(n)]
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("batch_*.py"):
        old.unlink()
    for i in range(0, n, PER_BATCH):
        name = "batch_%02d" % (i // PER_BATCH)
        (OUT / (name + ".py")).write_text(batch_text(name, cases[i:i + PER_BATCH], i))
    print("%d programs in %d batches in %s (seed %d)" % (n, (n + PER_BATCH - 1) // PER_BATCH, OUT, seed))
    return cases


class UpyAsm:
    """The encodings of MicroPython's rp2.asm_pio, written out here from its
    source (ports/rp2/modules/rp2.py) for the instructions these programs
    use. Enough to assemble the text the batches hold without a Pico."""
    NAMES = {"pins": 0, "x": 1, "y": 2, "null": 3, "gpio": 0, "pin": 6, "isr": 6, "osr": 7,
             "not_x": 1, "x_dec": 2, "not_y": 3, "y_dec": 4, "x_not_y": 5, "not_osre": 7,
             "noblock": 0x01, "block": 0x21, "iffull": 0x40, "ifempty": 0x40,
             "invert": lambda v: v | 0x08, "reverse": lambda v: v | 0x10}

    def __init__(self, body):
        self.labels, self.words = {}, []
        for self.final in (False, True):
            self.words = []
            exec(body, dict(self.NAMES, label=self.label, jmp=self.jmp, wait=self.wait, in_=self.in_,
                            out=self.out, push=self.push, pull=self.pull, mov=self.mov, set=self.set))

    def __getitem__(self, delay):                       # instr[delay]
        self.words[-1] |= delay << 8
        return self

    def word(self, value, target=None):
        if target is not None:
            value |= self.labels.get(target, 0) if not self.final else self.labels[target]
        self.words.append(value)
        return self

    def label(self, name):
        self.labels[name] = len(self.words)

    def jmp(self, cond, target=None):
        if target is None:
            cond, target = 0, cond
        return self.word(cond << 5, target)

    def wait(self, polarity, src, index):
        return self.word(0x2000 | polarity << 7 | (1 if src == 6 else 0) << 5 | index)

    def in_(self, src, n):
        return self.word(0x4000 | src << 5 | n & 31)

    def out(self, dest, n):
        return self.word(0x6000 | dest << 5 | n & 31)

    def push(self, a=0, b=0):
        v = a | b
        return self.word(0x8000 | ((v | (0 if v & 1 else 0x20)) & 0x60))

    def pull(self, a=0, b=0):
        v = a | b
        return self.word(0x8080 | ((v | (0 if v & 1 else 0x20)) & 0x60))

    def mov(self, dest, src):
        return self.word(0xA000 | dest << 5 | src)

    def set(self, dest, value):
        return self.word(0xE000 | dest << 5 | value)


def cmd_check(seed, n):
    """Each program's MicroPython text assembled as MicroPython would, and
    compared with this project's assembler: the two texts of a program must
    say the same thing."""
    rng = random.Random(seed)
    cases = [make_case(rng) for _ in range(n)]
    for k, case in enumerate(cases):
        text = upy_text(case, "p%d" % k)
        body = "\n".join(line[4:] for line in text.split("\n")[2:])
        want, prog, cfg = expected(case)
        got = UpyAsm(body).words
        assert got == list(prog.instructions), "program %d: %s\n%s" % (
            k, [hex(v) for v in got], [hex(v) for v in prog.instructions])
        stored = (OUT / ("batch_%02d.py" % (k // PER_BATCH))).read_text()
        assert text in stored and repr(want) in stored, "program %d is not in its batch as generated: run make" % k
    print("%d programs: the MicroPython text and the pioasm text give the same instruction words" % n)


def cmd_rehearse():
    """The batches' own runner, with the model standing in for the Pico:
    `rp2.StateMachine` here is a small class around the model. Every
    program must then come out "same". This tries the runner's code (the
    order of its steps, what it reads and compares), which is otherwise
    first run on the day somebody plugs in a Pico."""
    import types
    sys.path.insert(0, str(ROOT / "sw"))
    from mimic import isa  # noqa: F401
    from mimic.host import SMConfig
    from mimic.program import Program
    from mimic.sim import Sim

    class FakePin:
        IN, PULL_UP, PULL_DOWN = 0, 1, 2
        level = 0

        def __init__(self, n, mode, pull):
            FakePin.level = 1 if pull == FakePin.PULL_UP else 0

    class FakeSM:
        def __init__(self, n, prog, freq, in_base, jmp_pin):
            words, kw = prog
            self.b = Sim()
            self.b.pads_in = FakePin.level << PIN
            self.h = self.b.host
            p = Program("p", words, wrap_target=0, wrap=len(words) - 1)
            self.h.load_program(p, 0)
            c = SMConfig.for_program(p)
            c.set_in_pins(PIN).set_jmp_pin(PIN)
            c.set_in_shift(bool(kw["in_shiftdir"]), kw["autopush"], kw["push_thresh"])
            c.set_out_shift(bool(kw["out_shiftdir"]), kw["autopull"], kw["pull_thresh"])
            self.h.sm_init(0, c)

        def exec(self, text):
            self.h.sm_exec(0, UpyAsm(text).words[0])
            self.b.run(3)

        def put(self, word):
            self.h.put(0, word)

        def get(self):
            return self.h.get(0)

        def rx_fifo(self):
            return self.h.rx_level(0)

        def tx_fifo(self):
            return self.h.tx_level(0)

        def active(self, on):
            self.h.set_enabled(1, bool(on))
            self.b.run(3)
            FakeSM.current = self

    fake_rp2 = types.ModuleType("rp2")
    fake_rp2.StateMachine = FakeSM
    fake_rp2.PIO = lambda n: types.SimpleNamespace(remove_program=lambda prog: None)

    def asm_pio(**kw):
        def dec(f):
            import inspect
            body = "\n".join(line[4:] for line in inspect.getsource(f).split("\n")[2:])
            return (UpyAsm(body).words, kw)
        return dec
    fake_rp2.asm_pio = asm_pio
    fake_machine = types.ModuleType("machine")
    fake_machine.Pin = FakePin
    fake_time = types.ModuleType("time")
    fake_time.sleep_ms = lambda ms: FakeSM.current.b.run(200 * ms) if getattr(FakeSM, "current", None) else None
    different = total = 0
    for path in sorted(OUT.glob("batch_*.py")):
        scope = {"__name__": "batch"}
        source = path.read_text().replace("import time\n", "").replace("import rp2\n", "").replace(
            "from machine import Pin\n", "")
        scope.update(time=fake_time, rp2=fake_rp2, Pin=FakePin)
        import io
        import contextlib
        import linecache
        linecache.cache[str(path)] = (len(source), None, source.splitlines(True), str(path))
        exec(compile(source, str(path), "exec"), scope)
        for case in scope["CASES"]:
            FakeSM.current = None
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                bad = scope["one"](*case)
            total += 1
            different += bad
            if bad:
                print(buf.getvalue())
    print("%d programs through the batches' runner with the model as the chip: %d different" % (total, different))
    return different


def cmd_run(port):
    log, total, different = [], 0, 0
    batches = sorted(OUT.glob("batch_*.py"))
    if not batches:
        sys.exit("no batches: run `make` first")
    for path in batches:
        r = subprocess.run([sys.executable, "-m", "mpremote", "connect", port, "run", str(path)],
                           capture_output=True, text=True)
        out = r.stdout + r.stderr
        log.append("=== %s\n%s" % (path.name, out))
        same = sum(1 for line in out.splitlines() if line.startswith("same "))
        diff = len({line.split()[1] for line in out.splitlines() if line.startswith("DIFFERENT ")})
        total, different = total + same + diff, different + diff
        ended = any(line.startswith("batch ") for line in out.splitlines())
        print("%s: %d the same, %d different%s" % (path.name, same, diff, "" if ended else "   (DID NOT FINISH: see results.txt)"))
        for line in out.splitlines():
            if not line.startswith("same ") and not line.startswith("batch "):
                print("    " + line)
    (OUT / "results.txt").write_text("\n".join(log))
    print("\n%d programs run on the chip: %d as the model says, %d different" % (total, total - different, different))
    print("everything the Pico printed is in %s" % (OUT / "results.txt"))


if __name__ == "__main__":
    args = sys.argv[1:]

    def opt(name, default):
        return int(args[args.index(name) + 1]) if name in args else default
    if args[:1] == ["make"]:
        cmd_make(opt("--seed", 1), opt("--n", 300))
    elif args[:1] == ["check"]:
        cmd_check(opt("--seed", 1), opt("--n", 300))
    elif args[:1] == ["rehearse"]:
        sys.exit(1 if cmd_rehearse() else 0)
    elif args[:1] == ["run"] and len(args) >= 2:
        cmd_run(args[1])
    else:
        sys.exit(__doc__)
