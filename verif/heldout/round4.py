#!/usr/bin/env python3
"""Round four registration. Run without arguments for the pool, or with
round, draw HEX, task 'Exact Name', snapshot JAR or verify JAR.
No network access, decoder execution or signal generation.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "ae2ad2d47c53db8e519b83241db508e46aecd1e6"
JAR = "bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e"
SNAPSHOT = HERE / "specs4.tsv"
WHEN = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
ROUND = (int(WHEN.timestamp()) - 1692803367 + 2) // 3 + 1
N = 4


def snapshot(jar):
    """Extract catalogue metadata only. Label a table by its first occurrence."""
    if sha256(jar.read_bytes()).hexdigest() != JAR:
        raise ValueError("wrong IrpTransmogrifier jar")
    with ZipFile(jar) as archive:
        root = ET.fromstring(archive.read("IrpProtocols.xml"))
    tables = {}
    lines = ["# XML name\tsymbols\tfirst XML name with this table"]
    for p in root.findall("{*}protocol"):
        name = p.attrib["name"]
        irp = p.findtext("{*}irp")
        table = re.match(r"\s*\{[^}]*\}\s*<([^<>]+)>", irp)[1]
        size = table.count("|") + 1
        if size <= 2 or p.findtext("{*}parameter[@name='decodable']") == "false":
            continue
        first = tables.setdefault("".join(table.split()), name)
        lines.append(f"{name}\t{size}\t{first}")
    return "\n".join(lines) + "\n"


def rows(path):
    return [line.split("\t") for line in path.read_text().splitlines()
            if line and not line.startswith("#")]


def pool():
    excluded = {name for name, reason in rows(HERE / "touched4.tsv")}
    groups = defaultdict(list)
    for name, size, group in rows(SNAPSHOT):
        groups[group].append(name)
    if not excluded <= groups.keys():
        raise ValueError("unknown excluded table")
    return sorted(min(names, key=lambda s: (len(s), s))
                  for group, names in groups.items() if group not in excluded)


def draw(randomness):
    return rank(randomness, pool())[:N]


def rank(randomness, names):
    if not re.fullmatch("[0-9a-f]{64}", randomness):
        raise ValueError("expected 64 lower-case hex digits")
    return sorted(names, key=lambda name: (
        sha256(f"{randomness}:{name}".encode("utf-8")).digest(), name))


def task(name):
    if name not in pool():
        raise ValueError("not a round four name")
    slug = name.lower().replace(" ", "_")
    return (HERE / "BRIEF4.md").read_text().replace("<name>", name).replace(
        "<slug>", slug).replace("<base>", BASE).replace("<sha256>", JAR)


def digest(files):
    h = sha256()
    for p in sorted(files):
        h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def verify(jar):
    if snapshot(jar) != SNAPSHOT.read_text():
        raise ValueError("catalogue differs from specs4.tsv")
    verify_chip()
    print("Catalogue and frozen files match.")


def verify_chip():
    rtl = [p for p in (ROOT / "src").glob("*")
           if p.suffix in (".v", ".vh") and not p.name.startswith("RM_")]
    model = [ROOT / "sw/mimic" / f for f in ("asm.py", "isa.py", "model.py", "store.py")]
    if (len(rtl) != 11 or
            digest(rtl) != "63bd79ec47c674b5bfd6ae36aff11f3fb19dde24020c3a052c523fd2d5053559" or
            digest(model) != "cc0e2f8523469bb1dac576c2ddb8805e69779be13d781def7da99a3bd9ce8ba4"):
        raise ValueError("chip differs from registration")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("round")
    for command, arg in (("draw", "hex"), ("task", "name"), ("snapshot", "jar"), ("verify", "jar")):
        commands.add_parser(command).add_argument(arg)
    args = parser.parse_args()
    try:
        if args.command == "round":
            print("drand quicknet", ROUND, WHEN.isoformat())
            print(f"https://api.drand.sh/{CHAIN}/public/{ROUND}")
        elif args.command == "draw":
            print(*draw(args.hex), sep="\n")
        elif args.command == "task":
            print(task(args.name), end="")
        elif args.command == "snapshot":
            print(snapshot(Path(args.jar)), end="")
        elif args.command == "verify":
            verify(Path(args.jar))
        else:
            print(*pool(), sep="\n")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
