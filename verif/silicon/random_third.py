"""Run a single blind comparison with the 0x50 predictions."""
import argparse
import tempfile
from pathlib import Path
import random_machines as first
import random_second as second

HERE = first.HERE
EXPECTED = HERE / "third_expected.txt"
IDS = range(-1, 2048)


def script():
    # Reuse the complete window, readback, trial and cleanup functions.
    old = second.script()
    return (HERE / "pio_third.py").read_text() + "\n\n" + old[old.index("def window("):]


def expected():
    lines = EXPECTED.read_text().splitlines()
    values = [list(map(int, line.split())) for line in lines if not line.startswith("#")]
    if [r[0] for r in values] != list(IDS):
        raise ValueError("incomplete predictions")
    return {r[0]: r[1:] for r in values}


def compare(raw):
    bad = second.compare(raw, expected())
    print(len(bad), "of 2048 different")
    for k, message in bad.items():
        print(k, message)
    return bool(bad)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("emit", "run", "compare"):
        sub = commands.add_parser(name)
        if name == "run":
            sub.add_argument("port")
        sub.add_argument("file", type=Path)
    args = parser.parse_args()
    if args.command == "emit":
        with args.file.open("x") as out:
            out.write(script())
        return
    if args.command == "compare":
        raw = args.file.read_text()
    else:
        expected()
        with tempfile.TemporaryDirectory() as folder:
            board = Path(folder) / "third.py"
            board.write_text(script())
            raw = first.collect(args.port, board, args.file)
    raise SystemExit(compare(raw))


if __name__ == "__main__":
    main()
