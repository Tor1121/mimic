"""Which refill rule does the Pico follow? Predictions for pio_refill.py.

The model refills the OSR in the tick of the OUT that empties it. One case of
the public programs (120) and the driven wires of two more (121, 122) show the
Pico one tick later than that. Four rules explain it equally well, because the
program has only one such OUT. Each is applied to the model in memory. A case
says for each rule what the Pico should read.

    python refill_rules.py write      # needs the repository's model
    python refill_rules.py compare refill-readings.txt"""
import contextlib
import io
import sys
import types
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
EXPECTED = HERE / "pio_refill_expected.txt"
# Before the OUT, bits it takes, threshold, destination: does the refill wait?
RULES = {
    "model": lambda before, n, t, dest: False,
    "past-threshold": lambda before, n, t, dest: before + n > t,
    "count-past-32": lambda before, n, t, dest: before + n > 32,
    "takes-32": lambda before, n, t, dest: n == 32,
    "to-null": lambda before, n, t, dest: dest == 3,
}

# What the Pico does (pio_refill-2026-12-26.txt). None of the five rules above
# gave all 800 readings. The nearest, past-threshold, missed the 40 where a
# threshold of 32 is passed: the count stops at 32, so it cannot go past it. This
# correction was made after the readings. All 4,200 cases of pairs/ agree with it.
def measured(before, n, t, dest):
    return min(32, before + n) > t


def changed(model, waits):
    """The model, but where `waits` says so the refill comes a tick later."""
    class Changed(model):
        def _eval(self, sm, fifo, pins, irq, tick, enabled):
            before = sm.osr_cnt
            e = super()._eval(sm, fifo, pins, irq, tick, enabled)
            if e.pop and e.evaluated and e.instr >> 13 == 3 and before < sm.pull_thresh:
                n = e.instr & 31 or 32
                if waits(before, n, sm.pull_thresh, e.instr >> 5 & 7):
                    e.pop = False
                    e.nxt["osr"] = sm.osr >> n if sm.out_shiftdir else sm.osr << n & 0xffffffff
                    e.nxt["osr_cnt"] = min(32, before + n)
            return e
    return Changed


def readings(waits):
    import third_check as lock
    regs = lock.Bus("refill", None, changed(lock.Mimic, waits))
    env = {"__name__": "offline"}
    fake = types.SimpleNamespace(mem32=regs, disable_irq=lambda: 0, enable_irq=lambda key: None)
    out = io.StringIO()
    with patch.dict(sys.modules, machine=fake), contextlib.redirect_stdout(out):
        exec((HERE / "pio_refill.py").read_text(), env)
        env["main"]()
    return parse(out.getvalue())


def parse(text):
    lines = text.replace("\r", "").strip().split("\n")
    if lines[0] != "# refill" or lines[-1] != "# done":
        raise ValueError("incomplete readings")
    rows = {}
    for line in lines[1:-1]:
        k, trial, *rest = line.split()
        if int(trial) != len(rows.setdefault(int(k), [])) or len(rest) != 5:
            raise ValueError("unexpected line " + line)
        rows[int(k)].append(" ".join(rest))
    if list(rows) != list(range(len(rows))) or any(len(v) != 2 for v in rows.values()):
        raise ValueError("incomplete readings")
    return rows


def expected():
    table = {name: {} for name in RULES}
    for line in EXPECTED.read_text().splitlines():
        if not line.startswith("#"):
            k, name, *rest = line.split()
            table[name][int(k)] = " ".join(rest)
    return table


def compare(text):
    rows, table = parse(text), expected()
    if set(rows) != set(table["model"]):
        raise ValueError("wrong number of cases")
    print("repeats that differ:", sum(a != b for a, b in rows.values()))
    fits = []
    for name, want in table.items():
        bad = [k for k in rows if rows[k][0] != want[k] or rows[k][1] != want[k]]
        print(f"{name}: {len(bad)} of {len(rows)} different", bad[:8])
        fits += [name] * (not bad)
    print("explained by:", ", ".join(fits) or "none of these rules")
    return fits


def write():
    lines = ["# Case, rule, PC after each of 12 ticks, TX words left, X, Y, OSR. Made before any reading."]
    for name, waits in RULES.items():
        for k, (first, second) in readings(waits).items():
            assert first == second
            lines.append(f"{k} {name} {first}")
    EXPECTED.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["write"]:
        write()
    elif len(sys.argv) == 3 and sys.argv[1] == "compare":
        compare(Path(sys.argv[2]).read_text())
    else:
        raise SystemExit(__doc__)
