#!/usr/bin/env python3
"""Round five. Default lists the pool. Only the organiser runs this file."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import pool5
import proof5
from round4 import CHAIN, HERE, ROOT, digest, rank, rows

BASE = None  # FILL BEFORE MERGE: full repaired main SHA before registration
ROUND = None  # FILL BEFORE MERGE: one future quicknet round
N = 8
MIN_FAMILIES = 16
RTL = "14705ab33bd88694b02739877dd476438d594cfe2fdd7e30cc876bfa4410af0a"
MODEL = "b516df596a2bcb1dee54cd661ab7f36baa521d4933036ce1a8e82642575bcccf"
TABLES = ["inventory5.tsv", "records5.tsv", "refs5.tsv", "review5.tsv", "proof5.tsv"]


def verify_chip():
    rtl = [p for p in (ROOT / "src").glob("*")
           if p.suffix in (".v", ".vh") and not p.name.startswith("RM_")]
    model = [ROOT / "sw/mimic" / (name + ".py") for name in
             "asm isa model store sim host regs spi".split()]
    if len(rtl) != 11 or digest(rtl) != RTL or digest(model) != MODEL:
        raise ValueError("chip differs from registration")


def pool():
    if digest([HERE / f for f in TABLES]) != "6c2e51f03efbb3e373949888c537f0561c2ba7f6c512fb657b280e2026734579":
        raise ValueError("registration tables changed")
    proof5.validate()
    return sorted(name for _, name, _, _, decision in rows(HERE / "inventory5.tsv")
                  if decision == "keep")


def when():
    if not isinstance(BASE, str) or not re.fullmatch("[0-9a-f]{40}", BASE):
        raise ValueError("base is unset or invalid")
    if type(ROUND) is not int or ROUND <= 0:
        raise ValueError("quicknet round is unset")
    return datetime.fromtimestamp(1692803367 + 3 * (ROUND - 1), timezone.utc)


def beacon(response):
    """Consistency only. External verification of the quicknet signature is mandatory."""
    if datetime.now(timezone.utc) < when():
        raise ValueError("round is in the future")
    if type(response.get("round")) is not int or response["round"] != ROUND:
        raise ValueError("wrong round")
    signature = response.get("signature", "")
    if not re.fullmatch("[0-9a-f]{96}", signature):
        raise ValueError("bad signature format")
    randomness = sha256(bytes.fromhex(signature)).hexdigest()
    if randomness != response.get("randomness"):
        raise ValueError("randomness mismatch")
    return randomness


def require_pool(names):
    if len(names) != len(set(names)) or len(names) < MIN_FAMILIES:
        raise ValueError("registration stopped: need at least 16 distinct families")


def draw(randomness, names):
    when()
    require_pool(names)
    return rank(randomness, names)[:N]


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
    when()
    names = pool()
    require_pool(names)
    if name not in names:
        raise ValueError("unknown profile")
    (number, _, _, _, _, field, bounds, _), = [
        r for r in rows(HERE / "review5.tsv") if r[1] == name]
    device = pool5.catalogue(work)[int(number)]
    ref, description, timings = pool5.references(device)
    if ref[0] != name or ref not in rows(HERE / "refs5.tsv"):
        raise ValueError("reference mismatch")
    values = seeds(name, *map(int, bounds.split("-")))
    return (HERE / "BRIEF5.md").read_text().format(
        name=name, base=BASE, field=field, bounds=bounds, values=values,
        description=description, timings=timings, description_hash=ref[3], timings_hash=ref[4])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("round")
    for command in ("draw", "task"):
        sub = commands.add_parser(command)
        sub.add_argument("verified_response", type=Path)
        if command == "task":
            sub.add_argument("name")
            sub.add_argument("work", type=Path)
    args = parser.parse_args()
    try:
        verify_chip()
        names = pool()
        if not args.command:
            print(*names, sep="\n")
            return
        require_pool(names)
        when()
        if args.command == "round":
            print("drand quicknet", ROUND, when().isoformat())
            print(f"https://api.drand.sh/{CHAIN}/public/{ROUND}")
        else:
            randomness = beacon(json.loads(args.verified_response.read_text()))
            selected = draw(randomness, names)
            if args.command == "draw":
                print(*selected, sep="\n")
            elif args.name in selected:
                print(task(args.name, args.work.resolve()), end="")
            else:
                raise ValueError("name not drawn")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
