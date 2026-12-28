"""Collect a new log on Windows or score a saved one offline."""
import argparse
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import re

from cases import COUNT, HERE, generate

BOARD = HERE / "board.py"
EXPECTED = HERE / "expected.tsv"


def digest(text):
    return sha256(text.encode("ascii")).hexdigest()


def predictions(cases, traces):
    header = f"# PIO_COMPAT 0x50 board {digest(BOARD.read_text())}\n"
    return header + "".join(f"{k}\t{label}\t{digest(repr(c))}\t{trace}\n"
                            for k, ((label, c), trace) in enumerate(zip(cases, traces, strict=True)))


def expected(source):
    header, *lines = EXPECTED.read_text(encoding="ascii").splitlines()
    if header != "# PIO_COMPAT 0x50 board " + digest(source):
        raise ValueError("board script differs from prediction")
    table = []
    for k, line in enumerate(lines):
        key, label, fingerprint, trace = line.split("\t")
        length = 64 if "divider=" in label else 196
        if key != str(k) or len(trace) != length or not re.fullmatch("[0-9a-f]+", trace):
            raise ValueError(f"invalid prediction {k}")
        table.append((label, fingerprint, trace))
    if len(table) != COUNT:
        raise ValueError("missing predictions")
    return table


def ticks(trace):
    if len(trace) == 64:
        return [(int(trace[j:j+8], 16) >> bit) & 3
                for j in range(0, 64, 8) for bit in range(30, -1, -2)]
    return [trace[j:j+7] for j in range(0, len(trace), 7)]


def compare(raw, table, header):
    lines = iter(raw.splitlines())
    if next(lines, "") != header:
        raise ValueError("wrong experiment or prediction file")
    bad = repeats = 0
    for k, (label, _, want) in enumerate(table):
        pair = []
        for trial in range(2):
            fields = next(lines, "").split()
            if (len(fields) != 3 or fields[:2] != [str(k), str(trial)]
                    or len(fields[2]) != len(want) or not re.fullmatch("[0-9a-f]+", fields[2])):
                raise ValueError(f"malformed case {k} trial {trial}")
            got = fields[2]
            pair.append(got)
            if got != want:
                for t, (a, b) in enumerate(zip(ticks(want), ticks(got)), 1):
                    if a != b:
                        print(k, label, "trial", trial, "tick", t, "model", a, "read", b)
                        break
        bad += pair != [want, want]
        if pair[0] != pair[1]:
            print(k, label, "repeats differ")
            repeats += 1
    if list(lines) != ["# done"]:
        raise ValueError("incomplete or extra readings")
    print(bad, "of", len(table), "different,", repeats, "repeat mismatches")
    return bool(bad)


def collect(port, source, cases, log, header):
    if port.execute(source):
        raise ValueError("unexpected output loading board script")
    print(header, file=log)
    for start in range(0, len(cases), 20):
        batch = [c for _, c in cases[start:start+20]]
        log.write(port.execute(f"batch({start},{batch!r})\n"))
        log.flush()
        print(start+len(batch), "/", len(cases), flush=True)
    print("# done", file=log)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run")
    run.add_argument("port")
    run.add_argument("--cache", type=Path, default=Path.home()/".mimic-pio-sources")
    for cmd in (run, sub.add_parser("compare")):
        cmd.add_argument("file", type=Path)
    args = parser.parse_args()
    source = BOARD.read_text(encoding="ascii")
    table = expected(source)
    header = "# changed " + digest(EXPECTED.read_text(encoding="ascii"))
    if args.action == "run":
        from public_pio import Pico
        if args.file.exists():
            raise FileExistsError(args.file)
        cases = generate(args.cache)
        if predictions(cases, [row[2] for row in table]) != EXPECTED.read_text():
            raise ValueError("generated cases differ from frozen inputs")
        with args.file.open("x", encoding="ascii") as log, closing(Pico(args.port)) as port:
            collect(port, source, cases, log, header)
    raise SystemExit(compare(args.file.read_text(encoding="ascii"), table, header))


if __name__ == "__main__":
    main()
