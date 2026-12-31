#!/usr/bin/env python3
"""The organiser's script for the invented round. docs/invented.md is the plan.

    invented.py names                           the 40 sheets and their levels
    invented.py pack SHEETS.zip HARD.zip OUT    one zip per writer, from the commit BASE
    invented.py rehearse COMMIT OUT.zip         the same package for Practice Lane, without its solution
    invented.py receive DIR                     hash the 40 deliveries into deliveries.tsv
    invented.py seeds RESPONSE.json             the five runs of each sheet, from the public number
    invented.py score RESPONSE.json HIDDEN.zip HARD.zip DIR NUMBER...
                                                run and append to results.tsv
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "f4e61edb44ec9807b6034c5ddb88caeef49ee88e"  # the frozen commit that every writer got
ROUND = 35279212  # of drand quicknet, December 30, 2026, 14:30 UTC, published with the hashes of the deliveries
CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"

SEALED = {      # what each archive must be, fixed before any program was written
    "sheets-v3.zip": "f9bd41f958ef6aa888d392500daf1c9900fc98fb1771ee65bbf7b48b06e967b7",
    "hidden-v3.zip": "76b68bf8ceb5eefd36c85973b958d640bde5475fe91f246d9b693fed9ffa4d87",
    "sheets-hard2.zip": "9849c1cb0b6c8da90214828dcf17e88ace0e9b2d7ce0c3bbe459b3adfcd9798c",
    "hidden-hard2.zip": "e5504fd64ef26b768e88edd95cbc95bc47c658f6eabc2c0f52d8e4bf74cbcedd",
}
LEVELS = {
    "easy": (1, "Copperleaf, Sandglass, Lime Kite, Dewpath, Kestrel, Puffin, Starling, Ochre Bell, "
                "Mosslight, Driftwood"),
    "medium": (11, "Harbor Mint, Foxglove, Snowcap, Brass Orchard, Amber Stair, Nighthawk, Wicker, "
                   "Brookstone, Quince, Rain Barrel, Silver Loom, Painted Fin, Chalk Garden, Rust Finch, "
                   "Porcelain, Juniper"),
    "hard": (41, "Willow Fen, Saffron Gull, Marble Estuary, Dusky Aster, Elm Lantern, Bramble Ferry, "
                 "Osprey, Hazel Spire, Birch Delta, Orchid Sound, Slate Minnow, Clover Bay, Tawny Owl, "
                 "Pine Comet"),
}
SHEETS = {first + i: (name, level) for level, (first, names) in LEVELS.items()
          for i, name in enumerate(names.split(", "))}
MODES = ("vary", "vary", "vary", "min", "max")
HOUR = 3600


def opened(path, sealed):
    """The archive, only if it is the one that was announced."""
    data = Path(path).read_bytes()
    if sha256(data).hexdigest() != SEALED[sealed]:
        raise ValueError(f"{path} is not the announced {sealed}")
    return ZipFile(path)


def member(archive, pattern):
    found = [n for n in archive.namelist() if re.fullmatch(pattern, Path(n).name)]
    if len(found) != 1:
        raise ValueError(f"{len(found)} files fit {pattern}")
    return Path(found[0]).name, archive.read(found[0])


def base():
    if not isinstance(BASE, str) or not re.fullmatch("[0-9a-f]{40}", BASE):
        raise ValueError("BASE is not filled in")
    return BASE


def pack(easy, hard, out):
    archives = {n: a for a, ns in ((opened(easy, "sheets-v3.zip"), range(1, 41)),
                                   (opened(hard, "sheets-hard2.zip"), range(41, 55))) for n in ns}
    repository = subprocess.run(["git", "archive", "--format=zip", "--prefix=mimic/", base()],
                                cwd=ROOT, check=True, capture_output=True).stdout
    brief = subprocess.run(["git", "show", f"{base()}:verif/invented/BRIEF.md"],
                           cwd=ROOT, check=True, capture_output=True, text=True).stdout
    out.mkdir(parents=True, exist_ok=False)
    for number, (name, _) in SHEETS.items():
        sheet, text = member(archives[number], rf"0*{number}\D.*\.txt")
        _, interface = member(archives[number], r"INTERFACE\.txt")
        filled = brief.replace("{number}", f"{number:02}").replace("{name}", name).replace("{sheet}", sheet)
        with ZipFile(out / f"{number:02}_{name.replace(' ', '_')}.zip", "w", ZIP_DEFLATED) as z:
            z.writestr("BRIEF.md", filled)
            z.writestr(sheet, text)
            z.writestr("INTERFACE.txt", interface)
            z.writestr("mimic.zip", repository)
    return len(SHEETS)


def rehearse(commit, out):
    """One package to test the instructions with. It is not scored."""
    here = "verif/invented"
    repository = subprocess.run(
        ["git", "archive", "--format=zip", "--prefix=mimic/", commit, ".", f":(exclude){here}/rehearsal/lane*.py",
         f":(exclude){here}/practice/hidden", f":(exclude){here}/practice/FORMAT.md"],
        cwd=ROOT, check=True, capture_output=True).stdout

    def text(path):
        return subprocess.run(["git", "show", f"{commit}:{here}/{path}"], cwd=ROOT, check=True,
                              capture_output=True, text=True).stdout
    sheet = "01_Practice_Lane.txt"
    brief = text("BRIEF.md").replace("{number}", "00").replace("{name}", "Practice Lane").replace("{sheet}", sheet)
    brief += ("\n## Only in this package\n\nYour sheet is one of the two practice protocols. So its programs `rehearsal/lane*.py` "
              "and\nthe hidden tests in `practice/` were taken out. `ridge.py` is there.\n")
    with ZipFile(out, "x", ZIP_DEFLATED) as z:
        z.writestr("BRIEF.md", brief)
        z.writestr(sheet, text(f"practice/sheets/{sheet}"))
        z.writestr("INTERFACE.txt", text("practice/sheets/INTERFACE.txt"))
        z.writestr("mimic.zip", repository)


def deliveries(directory):
    """All 40 or nothing: a missing one is delivered as an empty file and fails."""
    files = {n: directory / f"{n:02}.zip" for n in SHEETS}
    missing = [n for n, f in files.items() if not f.is_file()]
    if missing:
        raise ValueError(f"no delivery for {missing}")
    return {n: sha256(f.read_bytes()).hexdigest() for n, f in files.items()}


def registered():
    rows = [line.split("\t") for line in (HERE / "deliveries.tsv").read_text().splitlines()]
    table = {int(n): h for n, _, h in rows}
    if set(table) != set(SHEETS):
        raise ValueError("deliveries.tsv does not hold the 40")
    return table


def when():
    if type(ROUND) is not int or ROUND <= 0:
        raise ValueError("ROUND is not filled in")
    return datetime.fromtimestamp(1692803367 + 3 * (ROUND - 1), timezone.utc)


def beacon(response):
    """Checks that the answer fits itself. The signature is checked with drand's own tool."""
    if datetime.now(timezone.utc) < when():
        raise ValueError("the round is in the future")
    signature = response.get("signature", "")
    if type(response.get("round")) is not int or response["round"] != ROUND:
        raise ValueError("another round")
    if not re.fullmatch("[0-9a-f]{96}", signature):
        raise ValueError("not a signature")
    if sha256(bytes.fromhex(signature)).hexdigest() != response.get("randomness"):
        raise ValueError("the number does not fit its signature")
    return response["randomness"]


def runs(randomness, number):
    """Five runs: (mode, seed, phase in ns)."""
    result = []
    for i, mode in enumerate(MODES):
        h = sha256(f"invented:{randomness}:{number}:{i}".encode()).digest()
        result.append((mode, int.from_bytes(h[:4], "big"), h[4] % 21))
    return result


def score(randomness, hidden, delivery, number):
    """The five results of one delivery, and whether it says that the chip works alone."""
    with tempfile.TemporaryDirectory() as work, ZipFile(delivery) as z:
        found = [n for n in z.namelist() if Path(n).name == "candidate.py"]
        if len(found) != 1:
            return ["no candidate.py"] * len(MODES), False
        candidate = Path(work) / "candidate.py"
        candidate.write_bytes(z.read(found[0]))
        alone = bool(re.search(rb"^ALONE = True\b", z.read(found[0]), re.M))
        results = []
        for mode, seed, phase in runs(randomness, number):
            command = [sys.executable, "-B", str(HERE / "bench.py"), str(hidden), str(number), str(seed),
                       str(candidate), "--mode", mode, "--phase", str(phase)]
            try:
                run = subprocess.run(command, capture_output=True, text=True, timeout=2 * HOUR,
                                     env={**os.environ, "INVENTED_VERILOG": "1"})
            except subprocess.TimeoutExpired:
                results.append("no end after two hours")
                continue
            if run.returncode not in (0, 1):
                raise RuntimeError(f"the bench failed on {number}: {run.stderr[-500:]}")
            results.append("pass" if run.returncode == 0 else run.stdout.split(mode, 1)[1].strip())
    return results, alone


def unpack(path, sealed, into):
    with opened(path, sealed) as z:
        z.extractall(into)
    (engine,) = Path(into).rglob("engine.py")
    return engine.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("names")
    sub = commands.add_parser("rehearse")
    sub.add_argument("commit")
    sub.add_argument("out", type=Path)
    for command, fields in (("pack", "sheets hard out"), ("receive", "directory"), ("seeds", "response"),
                            ("score", "response hidden hard directory")):
        sub = commands.add_parser(command)
        for field in fields.split():
            sub.add_argument(field, type=Path)
        if command == "score":
            sub.add_argument("number", type=int, nargs="+", choices=SHEETS)
    a = parser.parse_args()
    try:
        if a.command == "names":
            for number, (name, level) in SHEETS.items():
                print(f"{number:02}", name, level, sep="\t")
        elif a.command == "pack":
            print(pack(a.sheets, a.hard, a.out), "packages from", base())
        elif a.command == "rehearse":
            rehearse(a.commit, a.out)
        elif a.command == "receive":
            table = deliveries(a.directory)
            (HERE / "deliveries.tsv").write_text(
                "".join(f"{n:02}\t{SHEETS[n][0]}\t{h}\n" for n, h in table.items()))
        else:
            randomness = beacon(json.loads(a.response.read_text()))
            if a.command == "seeds":
                for number in SHEETS:
                    print(f"{number:02}", *(f"{m}:{s}:{p}" for m, s, p in runs(randomness, number)), sep="\t")
                return
            if deliveries(a.directory) != registered():
                raise ValueError("a delivery is not the one that was published")
            with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
                bundles = (unpack(a.hidden, "hidden-v3.zip", one), unpack(a.hard, "hidden-hard2.zip", two))
                for number in a.number:
                    results, alone = score(randomness, bundles[number > 40], a.directory / f"{number:02}.zip", number)
                    name, level = SHEETS[number]
                    verdict = "PASS" if results == ["pass"] * len(MODES) else "FAIL"
                    row = [f"{number:02}", name, level, verdict, "alone" if alone else "with host", *results]
                    with (HERE / "results.tsv").open("a") as f:
                        f.write("\t".join(row) + "\n")
                    print(*row, sep="\t", flush=True)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
