"""Recompute every E1 column entry and compare with the recorded probes."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = "25a1fff418cd6f2331195b4dfbae7309fe1f4255"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="clean design3 checkout")
    parser.add_argument("out", type=Path, help="new directory for traces and clocks")
    args = parser.parse_args()
    base, out = args.reference.resolve(), args.out.resolve()
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=base, text=True).strip() != REFERENCE:
        raise ValueError("Wrong recording revision")
    subprocess.run(["git", "diff", "--exit-code", "HEAD"], cwd=base, check=True)
    folder = base / "experiments/design3/pico/measured"
    sys.path.insert(0, str(folder))
    import combined
    import matrix
    import reproduce
    import run_d3y

    subprocess.run(["make", "-C", ROOT / "verif/replay"], check=True)
    out.mkdir()
    for name, runner in (("first", reproduce), ("last", run_d3y)):
        (out / name).mkdir()
        runner.replay(out / name, "E1", ROOT)
    results = matrix.load_trace(out / "first/E1", "E1")
    results.update(matrix.load_trace(out / "last/E1", "E1"))
    if results != matrix.rows_from_table((folder / "all.tsv").read_text())["E1"]:
        raise ValueError("Changed E1 predictions")
    combined.history()
    rows = matrix.E.archive() + combined.observations()
    differences = [(r.group, r.key) for r in rows
                   if not matrix.E.same(r.group, results[r.group, r.key], r.observed)]
    print(len(rows), "observations,", len(differences), "differences", differences)


if __name__ == "__main__":
    main()
