#!/usr/bin/env python3
"""Round five. Default lists the pool. Only the organiser runs this file."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

import pool5
import proof5
from round4 import HERE, ROOT, digest, rows

BASE = "2e17f740fb854a58653172cb1c84a499c2916902"
MIN_FAMILIES = 16
RTL = "14705ab33bd88694b02739877dd476438d594cfe2fdd7e30cc876bfa4410af0a"
MODEL = "6cabc0505c56f8bf4cb40ae5141e174fab0a73c17cf4c9b97f5e034da60b38c7"
TABLES = ["inventory5.tsv", "records5.tsv", "refs5.tsv", "review5.tsv", "proof5.tsv"]


def verify_chip(root=ROOT):
    rtl = [p for p in (root / "src").glob("*")
           if p.suffix in (".v", ".vh") and not p.name.startswith("RM_")]
    model = [root / "sw/mimic" / (name + ".py") for name in
             "asm isa model store sim host regs spi".split()]
    if len(rtl) != 11 or digest(rtl) != RTL or digest(model) != MODEL:
        raise ValueError("chip differs from registration")


def pool():
    if digest([HERE / f for f in TABLES]) != "6c2e51f03efbb3e373949888c537f0561c2ba7f6c512fb657b280e2026734579":
        raise ValueError("registration tables changed")
    proof5.validate()
    return sorted(name for _, name, _, _, decision in rows(HERE / "inventory5.tsv")
                  if decision == "keep")


def tasks():
    if not isinstance(BASE, str) or not re.fullmatch("[0-9a-f]{40}", BASE):
        raise ValueError("base is unset or invalid")
    names = pool()
    if len(names) != len(set(names)) or len(names) < MIN_FAMILIES:
        raise ValueError("registration stopped: need at least 16 distinct families")
    if not all(re.fullmatch("[a-zA-Z0-9_]+", name) for name in names):
        raise ValueError("invalid profile name")
    return names


def seeds(name, low, high):
    if high - low < 2:
        raise ValueError("short seed range")
    result = []
    i = 0
    while len(result) < 3:
        h = sha256(f"5:{name}:{i}".encode()).digest()
        value = low + int.from_bytes(h, "big") % (high - low + 1)
        if value not in result:
            result.append(value)
        i += 1
    return result


def task(name, work):
    names = tasks()
    if name not in names:
        raise ValueError("unknown profile")
    return expand(name, names, pool5.catalogue(work))


def expand(name, names, devices):
    (number, _, _, _, _, field, bounds, _), = [
        r for r in rows(HERE / "review5.tsv") if r[1] == name]
    device = devices[int(number)]
    ref, description, timings = pool5.references(device)
    refs = rows(HERE / "refs5.tsv")
    if ref[0] != name or ref not in refs:
        raise ValueError("reference mismatch")
    values = seeds(name, *map(int, bounds.split("-")))
    prompt = (HERE / "BRIEF5.md").read_text(encoding="utf-8").format(
        name=name, base=BASE, field=field, bounds=bounds, values=values,
        description=description, timings=timings, description_hash=ref[3], timings_hash=ref[4])
    other = "|".join(re.escape(n.casefold()) for n in names if n != name)
    private = [*TABLES, "rtl_433", *pool5.FORMATS, ".json"]
    for _, source, source_hash, *_ in refs:
        private.extend([source, source_hash])
    text = prompt.casefold()
    if (re.search(rf"(?<![a-z0-9])({other})(?![a-z0-9])", text)
            or any(t.casefold() in text for t in private)):
        raise ValueError("unexpected reference in prompt")
    return prompt


def pack(work, output):
    """Copy one frozen export into each archive. Never walk the checkout or work."""
    names = tasks()
    if output.resolve().is_relative_to(ROOT):
        raise ValueError("keep writer archives outside the repository")
    if output.exists():
        raise ValueError("output directory already exists")
    devices = pool5.catalogue(work)
    export = subprocess.check_output(
        ["git", "--no-replace-objects", "archive", "--format=zip", "--prefix=mimic/", BASE],
        cwd=ROOT)
    with TemporaryDirectory() as directory, ZipFile(BytesIO(export)) as archive:
        archive.extractall(directory)
        verify_chip(Path(directory) / "mimic")
    with TemporaryDirectory(dir=output.parent) as directory:
        for name in names:
            prompt = expand(name, names, devices)
            path = Path(directory) / f"{name}.zip"
            path.write_bytes(export)
            with ZipFile(path, "a") as archive:
                archive.comment = b""
                archive.writestr(ZipInfo("BRIEF5.md"), prompt.encode())
        Path(directory).rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    single = commands.add_parser("task", help="print one expanded brief")
    single.add_argument("name")
    single.add_argument("work", type=Path)
    batch = commands.add_parser("pack", help="make all writer zips in a new directory")
    batch.add_argument("work", type=Path)
    batch.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        verify_chip()
        if args.command == "task":
            print(task(args.name, args.work.resolve()), end="")
        elif args.command == "pack":
            pack(args.work.resolve(), args.output.resolve())
        else:
            print(*tasks(), sep="\n")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
