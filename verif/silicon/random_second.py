"""Host entry point for the held-out Pico W experiment."""
import argparse
import io
import sys
import tempfile
import types
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import machines_rules as rules
import random_machines as first

HERE = first.HERE
IDS = range(-1, 2048)
VARIANTS = ("late-spend", "late-ignore", "strict-spend", "strict-ignore")


def script():
    # Share the reviewed readback, cleanup and two-trial loop unchanged.
    original = first.SCRIPT.read_text()
    read = original[original.index("def read_sm"):original.index("def one(")]
    return (HERE / "pio_second.py").read_text() + "\n\n" + read + original[original.index("def main("):]


def build(variant, fault=None):
    divider, out = variant.split("-")
    changes = [] if fault == "divider" else list(rules.LATE if divider == "late" else rules.STRICT)
    before, _ = rules.EXEC
    ignore = ["skip"]
    if out == "ignore":
        ignore.append("(exec_new is not None and op == isa.OP_OUT)")
    if fault == "mov":
        ignore.append("(exec_new is not None and op == isa.OP_MOV)")
    changes.append((before, 'nxt["delay"] = 0 if ' + " or ".join(ignore) + " else delay"))
    if fault == "irq":
        changes.append(("if self.measured and sm.phase and not irq & (1 << sm.wait_index):",
                        "if False:"))
    return rules.model(changes)


def rehearse(variant, ids=IDS, fault=None):
    model = build(variant, fault)
    from test_silicon_irq_release import Registers, R

    class Bus(Registers):
        def access(self, *bus):
            # Two idle clocks are enough to retire a forced instruction.
            chip.step(chip.pads_out)
            chip.step(chip.pads_out)
            return chip.step(chip.pads_out, bus)

    regs = Bus(0)
    regs.GLOBAL = dict(regs.GLOBAL)
    regs.GLOBAL.update({60: R.DBG_PADOUT, 64: R.DBG_PADOE})
    chip = regs.chip = model()
    chip.write(R.PIO_COMPAT, 1 << R.PIO_COMPAT_MEASURED_LSB)
    traces = []

    def settle(us):
        # The first experiment measured one extra pad clock. Apply it to
        # both WAIT and the sampler. Keep an independent writer history.
        previous = 0
        history = []
        for _ in range(270):
            pins = chip.pads_out & chip.pads_oe
            chip.step(previous)
            previous = pins
            history.append((chip.pads_out >> 2) & 3)
        assert [sm.pc for sm in chip.sm[:3]] == [1, 16, 0]
        traces.append(history)

    fake = types.SimpleNamespace(mem32=regs, freq=lambda: 125000000)
    stream = io.StringIO()
    with patch.dict(sys.modules, machine=fake), patch("time.sleep_us", settle, create=True), \
            redirect_stdout(stream):
        env = {"__name__": "__main__" if ids is IDS else "offline"}
        exec(script(), env)
        if ids is not IDS:
            env["main"](ids)
    assert all(x == 5 for x in regs.pads.values())
    raw = stream.getvalue()
    rows = first.parse(raw, ids)
    pos = seen = total = 0
    for k in ids:
        row = rows[k, 0]
        assert row == rows[k, 1], k
        windows = env["case"](k)[2]
        size = len(row) // windows
        trace = traces[pos]
        samples = []
        for j in range(windows):
            part = row[j*size:(j+1)*size]
            assert part[0] >> 20 == 8 and part[:5]+part[13:] == row[:5]+row[13:size], k
            samples.extend(first.samples(part))
        assert all(t == trace for t in traces[pos:pos+2*windows])
        pos += 2*windows
        assert samples == ([0]*4 + trace)[:128*windows], k
        if k >= 0:
            for i, (x, y) in enumerate(zip([0]+trace, trace)):
                edges = bin(x ^ y).count("1")
                total += edges
                seen += edges * (i+4 < len(samples))
    print(variant, fault, len(ids)-1, "visible edges", seen, "of", total, flush=True)
    return raw


def path(variant):
    return HERE / ("second_" + variant + ".txt")


def predict(variant):
    rows = first.parse(rehearse(variant), IDS)
    with path(variant).open("x") as out:
        print("# MEASURED model", variant, "predictions. Second Pico measurements pending.", file=out)
        for k in IDS:
            print(k, *rows[k, 0], file=out)


def freeze():
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(predict, VARIANTS))


def expected(variant):
    rows = [list(map(int, line.split())) for line in path(variant).read_text().splitlines()
            if not line.startswith("#")]
    if [r[0] for r in rows] != list(IDS):
        raise ValueError("incomplete predictions")
    return {row[0]: row[1:] for row in rows}


def compare(raw, predictions, ids=IDS):
    rows = first.parse(raw, ids)
    for trial in range(2):
        if rows[-1, trial] != predictions[-1]:
            raise ValueError("control differs from the frozen four-clock step")
    bad = {}
    for k in ids:
        a, b = rows[k, 0], rows[k, 1]
        if a != b:
            bad[k] = "repeats differ"
        elif a != predictions[k]:
            if len(a) != len(predictions[k]):
                bad[k] = "length"
            else:
                j = next(i for i, v in enumerate(a) if v != predictions[k][i])
                bad[k] = f"word {j} expected {predictions[k][j]} got {a[j]}"
    return bad


def report(raw):
    results = {}
    for name in VARIANTS:
        results[name] = compare(raw, expected(name))
        print(name, len(results[name]), "different")
    for k in sorted(set.intersection(*(set(bad) for bad in results.values()))):
        print("unexplained", k, "relative to late-spend", results["late-spend"][k])
    if all(results.values()):
        raise SystemExit(1)


def coverage():
    from collections import Counter
    env = {"__name__": "offline"}
    with patch.dict(sys.modules, machine=types.SimpleNamespace(mem32=None, freq=None)), \
            patch("time.sleep_us", None, create=True):
        exec(script(), env)
    totals, integer, frac, pushes, pulls = (Counter() for _ in range(5))
    for k in range(env["COUNT"]):
        left, right, windows = env["case"](k)
        totals["windows"] += windows
        for i, (div, shift, child, tx, words) in enumerate((left, right)):
            integer[div >> 8] += 1
            frac[div & 255] += 1
            assert 1 <= div >> 8 <= 20 and len(words) <= 13
            if shift & 0x10000:
                pushes[(shift >> 20 & 31) or 32] += 1
            if shift & 0x20000:
                pulls[(shift >> 25 & 31) or 32] += 1
            for j, word in enumerate(words):
                op = word & 0xe0ff
                delay = word >> 8 & 31
                if op in (env["MOV"], env["OUT"]):
                    name = "OUT" if op == env["OUT"] else "MOV"
                    if name == "OUT":
                        assert tx == (child,) and words[j-1] == 0x80a0
                    assert child & 0xe0ff in (env["ON"], env["WAIT"])
                    totals[name + (" delayed" if delay else " no delay")] += 1
                    if child & 0xe0ff == env["WAIT"]:
                        totals[name + " stalled child"] += 1
                if op >> 13 == 0:
                    assert op >> 5 == 3 and j + 2 < len(words)
                    assert op & 31 == 2 + 15*i + j + 2
                    totals["JMP taken" if words[j-1] == 0xe040 else "JMP not taken"] += 1
                if op == env["WAIT"]:
                    totals["WAIT GPIO"] += 1
                if op >> 5 == 0xc020 >> 5:
                    totals["IRQ WAIT"] += 1
                if delay == 31:
                    totals["delay 31"] += 1
    print(dict(totals))
    print("whole parts", sorted(integer.items()))
    print("distinct fractions", len(frac), [(f, frac[f]) for f in (0, 1, 96, 160, 192, 255)])
    print("push", sorted(pushes.items()), "pull", sorted(pulls.items()))
    variants = [expected(name) for name in VARIANTS]
    for i, j in ((0, 2), (1, 3), (0, 1), (2, 3)):
        print(VARIANTS[i], "vs", VARIANTS[j], sum(variants[i][k] != variants[j][k] for k in IDS))
    print("all four distinct", sum(len({tuple(v[k]) for v in variants}) == 4 for k in IDS))
    print("divider regardless of OUT", sum(
        {tuple(v[k]) for v in variants[:2]}.isdisjoint(tuple(v[k]) for v in variants[2:]) for k in IDS))


def sensitivity():
    ids = range(-1, 64)
    want = expected("late-spend")
    for fault in ("irq", "mov", "divider", "out"):
        variant = "late-ignore" if fault == "out" else "late-spend"
        bad = compare(rehearse(variant, ids, fault), want, ids)
        assert bad, fault
        print(fault, len(bad), "of 64, first", min(bad), bad[min(bad)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("predict", "coverage", "faults", "rehearse"):
        commands.add_parser(name)
    for name in ("run", "compare", "emit"):
        sub = commands.add_parser(name)
        if name == "run":
            sub.add_argument("port")
        sub.add_argument("file", type=Path)
    args = parser.parse_args()
    if args.command == "emit":
        with args.file.open("x") as out:
            out.write(script())
    elif args.command == "predict":
        freeze()
    elif args.command == "coverage":
        coverage()
    elif args.command == "faults":
        sensitivity()
    elif args.command == "rehearse":
        report(rehearse("late-spend"))
    elif args.command == "compare":
        report(args.file.read_text())
    else:
        with tempfile.TemporaryDirectory() as folder:
            board = Path(folder) / "second.py"
            board.write_text(script())
            report(first.collect(args.port, board, args.file))


if __name__ == "__main__":
    main()
