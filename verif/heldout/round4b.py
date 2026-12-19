#!/usr/bin/env python3
"""DSView registration. No argument lists the pool. See docs/held-out-4b.md."""
import argparse
import ast
from hashlib import sha256
from pathlib import Path
import subprocess
import warnings

import round4

HERE = Path(__file__).resolve().parent
REVISION = "2e9e2c8e726df4ef5687d39b83d4f797cc44b574"
INVENTORY = HERE / "dsview-2e9e2c8.tsv"
N = 4


def snapshot(repo):
    """Read class attributes without importing any decoder."""
    def git(*args):
        return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()

    if git("rev-parse", "HEAD") != REVISION or git("status", "--porcelain"):
        raise ValueError("expected clean DSView at " + REVISION)
    lines = ["# directory\tid\tinputs\ttags"]
    root = repo / "libsigrokdecode4DSL/decoders"
    for path in sorted(root.glob("*/pd.py")):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            module = ast.parse(path.read_bytes())
        decoder, = [c for c in module.body if isinstance(c, ast.ClassDef) and c.name == "Decoder"]
        fields = {n.targets[0].id: ast.literal_eval(n.value) for n in decoder.body
                  if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                  and n.targets[0].id in ("id", "inputs", "tags")}
        lines.append("\t".join([path.parent.name, fields["id"], ",".join(fields["inputs"]),
                                ",".join(fields["tags"])]))
    return "\n".join(lines) + "\n"


def pool():
    old = {r[0] for r in round4.rows(HERE / "decoders-71f4514.tsv")}
    candidates = {name for name, _, inputs, tags in round4.rows(INVENTORY)
                  if inputs == "logic" and "Util" not in tags.split(",")
                  and name != "example" and name not in old}
    out = {name for name, reason in round4.rows(HERE / "touched4b.tsv")}
    if not out <= candidates:
        raise ValueError("exclusion outside the new raw decoder set")
    return sorted(candidates - out)


def draw(randomness):
    return round4.rank(randomness, pool())[:N]


def task(name):
    if name not in pool():
        raise ValueError("not in the DSView pool")
    decoder, = [r[1] for r in round4.rows(INVENTORY) if r[0] == name]
    (channels, scope, field, low, high), = [
        r[1:] for r in round4.rows(HERE / "profiles4b.tsv") if r[0] == name]
    refs = [f"{digest}  {url}" for key, url, digest in round4.rows(HERE / "specs4b.tsv")
            if key == name]
    if not refs:
        raise ValueError("missing specification")
    checks = [sha256((HERE / f).read_bytes()).hexdigest() + "  " + f
              for f in ("build4b.sh", "capture4.c")]
    return (HERE / "BRIEF4b.md").read_text().format(
        name=name, decoder=decoder, channels=channels, scope=scope, field=field,
        low=low, high=high, base=round4.BASE, revision=REVISION,
        checks="\n".join(checks), refs="\n".join(refs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("round")
    for command, arg in (("draw", "hex"), ("task", "name"), ("snapshot", "repo"), ("verify", "repo")):
        commands.add_parser(command).add_argument(arg)
    args = parser.parse_args()
    try:
        if args.command == "round":
            print("drand quicknet", round4.ROUND, round4.WHEN.isoformat())
            print(f"https://api.drand.sh/{round4.CHAIN}/public/{round4.ROUND}")
        elif args.command == "draw":
            print(*draw(args.hex), sep="\n")
        elif args.command == "task":
            print(task(args.name), end="")
        elif args.command == "snapshot":
            print(snapshot(Path(args.repo)), end="")
        elif args.command == "verify":
            if snapshot(Path(args.repo)) != INVENTORY.read_text():
                raise ValueError("DSView inventory mismatch")
            round4.verify_chip()
            if sorted(r[0] for r in round4.rows(HERE / "profiles4b.tsv")) != pool():
                raise ValueError("profile list differs from pool")
            if {r[0] for r in round4.rows(HERE / "specs4b.tsv")} != set(pool()):
                raise ValueError("specification list differs from pool")
            for name in pool():
                task(name)
            print("Inventory, chip and task coverage match.")
        else:
            print(*pool(), sep="\n")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
