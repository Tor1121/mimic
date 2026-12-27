"""Collect a fresh step-pair log or compare a saved one. Windows Python 3.11+."""
import argparse
import contextlib
import hashlib
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
RULES = ("model", "past-threshold", "count-past-32", "takes-32", "to-null")
N = 4200


def expected():
    lines = (HERE/"expected.tsv").read_text(encoding="ascii").splitlines()
    board = (HERE/"board.py").read_text(encoding="ascii")
    if lines[0] != "# board "+hashlib.sha256(board.encode()).hexdigest():
        raise ValueError("board script does not match predictions")
    if lines[1].split() != ["case", "split", *RULES, "steps"]:
        raise ValueError("wrong rule order")
    table = []
    for i, line in enumerate(lines[2:]):
        key, mark, *predictions, steps = line.split("\t")
        if key != str(i) or len(predictions) != len(RULES) or len(steps.split()) != 9:
            raise ValueError("malformed prediction")
        if mark != ("*" if len(set(predictions)) > 1 else "-"):
            raise ValueError("wrong split flag")
        table.append((predictions, steps.split()))
    if len(table) != N:
        raise ValueError("missing cases")
    return board, table


def explain(k, raw, pred, steps):
    # Localize the earliest PC mismatch. The preceding tick may have
    # consumed the time or data that the following tick needed.
    pc = raw.split()[0]
    t = next((i for i, (x, y) in enumerate(zip(pc, pred.split()[0])) if x != y), None)
    at = max(0, t-1) if t is not None else 0
    where = "tick "+str(t+1) if t is not None else "end/fast, first pair"
    print(k, where, steps[at], "->", steps[at+1], "model", pred, "read", raw)
    if t is None:
        print("  trace", " -> ".join(steps))


def compare(text, table):
    lines = iter(text.splitlines())
    if next(lines, "") != "# step-pairs":
        raise ValueError("wrong file")
    different = [0]*len(RULES)
    new = repeats = 0
    for k, (predictions, steps) in enumerate(table):
        values = []
        for trial in range(2):
            row = next(lines, "").split()
            if (len(row) != 6 or row[:2] != [str(k), str(trial)] or
                    not all(v.isascii() and v.isdecimal() for v in row[2:]) or len(row[2]) != 9):
                raise ValueError(f"malformed case {k} trial {trial}")
            values.append(" ".join(row[2:]))
        fits = []
        for i, pred in enumerate(predictions):
            if values[0] == values[1] == pred:
                fits.append(RULES[i])
            else:
                different[i] += 1
        if "model" not in fits:
            repeats += values[0] != values[1]
            new += not fits
            for value in dict.fromkeys(values):
                if value != predictions[0]:
                    explain(k, value, predictions[0], steps)
            print("  fits", ", ".join(fits) or "none", "repeat mismatch" if values[0] != values[1] else "")
    if list(lines) != ["# done"]:
        raise ValueError("incomplete or extra readings")
    for rule, n in zip(RULES, different):
        print(rule, n, "different")
    print(new, "outside all rules,", repeats, "repeat mismatches")
    print("whole-file fit", ", ".join(r for r,n in zip(RULES, different) if not n) or "none")
    return bool(different[0])


def collect(port, source, log):
    if port.execute(source):
        raise ValueError("unexpected board output")
    log.write("# step-pairs\n")
    for start in range(0, N, 40):
        end = min(start+40, N)
        log.write(port.execute(f"batch(range({start},{end}))\n"))
        log.flush()
        print(end, "/", N, flush=True)
    log.write("# done\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("port")
    for cmd in (run, sub.add_parser("compare")):
        cmd.add_argument("file", type=Path)
    args = ap.parse_args()
    source, table = expected()
    if args.cmd == "run":
        sys.path.insert(0, str(HERE.parent/"public"))
        from public_pio import Pico
        with args.file.open("x", encoding="ascii") as log, contextlib.closing(Pico(args.port)) as port:
            collect(port, source, log)
    raise SystemExit(compare(args.file.read_text(encoding="ascii"), table))


if __name__ == "__main__":
    main()
